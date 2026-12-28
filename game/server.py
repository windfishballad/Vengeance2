"""The game in the browser.   python game/server.py   then http://localhost:8020

The page shows the position and sends what the person does; the rules, the dice and the AI are here.
"""
import argparse
import json
import mimetypes
import threading
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from players import Players, Review, catalogue, described
import veng
from table import RealTable, Refused, Table, as_dict, shown

WEB = Path(__file__).resolve().parent / "web"
mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("model/gltf-binary", ".glb")


class Game:
    def __init__(self):
        self.players, self.table, self.lock, self.id = Players(), None, threading.Lock(), 0
        self.position = 0                       # the number of the last position of the last game
        self.left = None                        # the game left for a real board
        self.analysis, self.review = dict(kind="off"), Review(self.players.analyst)

    def call(self, name, q):
        analyst = self.players.analyst
        if name == "estimate":                  # asked several times a second, even while an AI thinks
            analyst.watch()
            a, best = analyst.answer, self.preferred()
            return dict(estimate=a and {k: v for k, v in a.items() if k not in ("play", "q")}, analysis=analyst.q["kind"], verdict=self.review.verdict(),
                        best=best and dict(position=best[2]["position"], moves=[dict(origin=m["origin"], to=m["to"], gf=m["gf"]) for m in shown(best[0], best[1])]))
        if name == "best":
            if q.get("game") != self.id: return dict(best=None)
            best = self.preferred()
            if not best: return dict(best=self.review.best())
            s, moves, a = best
            return dict(best=dict(before=as_dict(s), dice=self.table.dice, simulations=a["simulations"], moves=shown(s, moves)))
        if name == "analysis":
            self.analysis = described(q["player"], analysis=True)
            analyst.configure(self.analysis)
            return dict(analysis=self.analysis)
        if name in ("new", "seat", "end", "real", "return"): self.players.cancel.set()     # an AI who is thinking stops at once
        with self.lock:
            self.players.cancel.clear()
            if name == "players": return dict(catalogue(), playing=self.table is not None, analysis=self.analysis)
            if name == "new":
                seats, order = [described(x) for x in q["seats"]], q.get("order")
                if len(seats) != 4: raise Refused("four players are needed")
                if order is not None and sorted(order) != [0, 1, 2, 3]: raise Refused("bad order of play")
                position = self.table.position if self.table else self.position
                self.table, self.id = Table(seats, self.players.choose, order, q.get("seed")), self.id + 1
                self.table.position = position + 1             # never the number of an older position
                self.review.last = self.left = None
                return self.answer(self.table.view())
            t = self.table
            if name == "real":                  # from the position on the table, or from the start
                if t and t.done: raise Refused("validate this move or undo it first")
                self.left = t if t and not isinstance(t, RealTable) else self.left
                old = t if t and t.s.phase != veng.OVER else None
                self.table = RealTable(old and old.s, old.order if old else (0, 1, 2, 3), (t.position if t else self.position) + 1)
                if old and old.s.phase == veng.PLAY: self.table.dice = list(old.dice)
                self.id, self.review.last = self.id + 1, None
                return self.answer(self.table.view())
            if t is None: raise Refused("no game")
            if name != "state" and q.get("game") != self.id: raise Refused("another game has started")
            if name == "seat":
                t.seats[int(q["seat"])] = described(q["player"])
                return self.answer(t.view())
            if name == "end":
                self.table, self.position, self.review.last, self.left = None, t.position, None, None
                analyst.rest()
                return dict(ended=True)
            if name == "return":
                if not self.left: raise Refused("no game to go back to")
                self.table, self.left, self.id, self.review.last = self.left, None, self.id + 1, None
                self.table.position = t.position + 1
                return self.answer(self.table.view())
            f = dict(state=t.view, throw=t.throw, undo=t.undo, validate=t.validate, ai=t.ai,
                     move=lambda: t.move(int(q["origin"]), int(q["to"]), bool(q["gf"])),
                     shoot=lambda: t.shoot(backward=q.get("backward", False)))
            if isinstance(t, RealTable):
                place = lambda x: x if isinstance(x, str) else ""
                f.update(shoot=lambda: t.shoot(wheel=int(q["wheel"])), reset=t.reset, follow=lambda: t.follow(self.wanted(q["position"])),
                         put=lambda: t.put(int(q["player"]), int(bool(q["gf"])), place(q["from"]), place(q["to"])),
                         turn=lambda: t.turn(int(q["player"]), q["phase"], q.get("dice", ()), bool(q.get("one")), int(q.get("shots", 1)), bool(q.get("extra")), q.get("order")))
            if name in ("put", "turn", "reset", "undo") and name in f:      # these are not plays to judge
                before, v = t.position, f[name]()
                if t.position != before: self.review.last = None
                return self.answer(v)
            if name not in f: raise Refused("unknown request")
            return self.answer(f[name]())

    def answer(self, view):
        self.review.follow(self.table)
        self.players.analyst.look(self.table.s, self.table.position)
        return dict(view, game=self.id, left=self.left is not None)

    def preferred(self):
        """On a real board: the position, the play which the analyst prefers now, and its answer"""
        a, t = self.players.analyst, self.table
        with a.lock: answer, s = a.answer, a.s
        if not isinstance(t, RealTable) or s is None or s.phase != veng.PLAY or not answer or answer.get("play") is None: return None
        return s, veng.legal_plays(s)[answer["play"]].moves, answer

    def wanted(self, position):
        best = self.preferred()
        if not best or best[2]["position"] != self.table.position or position != self.table.position: raise Refused("the analysis has no move for this position yet")
        return best[1]


class Handler(BaseHTTPRequestHandler):
    game = None
    protocol_version = "HTTP/1.1"

    def send(self, code, body, kind):
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        f = (WEB / self.path.split("?")[0].lstrip("/")).resolve()
        if f.is_dir(): f = f / "index.html"
        if not f.is_relative_to(WEB) or not f.is_file(): return self.send(404, b"not found", "text/plain")
        self.send(200, f.read_bytes(), mimetypes.guess_type(f.name)[0] or "application/octet-stream")

    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        # Another web site open in the browser must not be able to play
        if self.headers.get_content_type() != "application/json": return self.send(415, b"{}", "application/json")
        try: code, out = 200, self.game.call(self.path.removeprefix("/api/"), json.loads(body or b"{}"))
        except Refused as e: code, out = 409, dict(error=str(e))
        except (KeyError, ValueError, TypeError) as e: code, out = 400, dict(error=f"bad request: {e!r}")
        except Exception as e:
            traceback.print_exc()
            code, out = 500, dict(error=repr(e))
        self.send(code, json.dumps(out).encode(), "application/json")

    def log_message(self, *a): pass


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--port", type=int, default=8020)
    o = ap.parse_args()
    Handler.game = Game()
    print(f"http://localhost:{o.port}", flush=True)
    ThreadingHTTPServer(("127.0.0.1", o.port), Handler).serve_forever()
