"""PPO by self-play, from scratch: one network plays the four seats, rewarded only for winning.

  python ai/train.py --minutes 60
  python ai/train.py --minutes 60 --resume runs/ppo-.../last.pt

Everything goes to runs/ppo-<date>/: log.txt, log.jsonl, last.pt, and a copy of the code.
"""
import argparse
import json
import shutil
import sys
import time
from pathlib import Path

import numpy as np
import torch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))


def seen_by(x, who):
    """From absolute seats to seats counted from `who` (the last axis has 4 players)"""
    return x.gather(-1, (who[..., None].long() + torch.arange(4, device=x.device)) % 4)


def absolute(x, who):
    return x.gather(-1, (torch.arange(4, device=x.device) - who[..., None].long()) % 4)


def targets(v, m, over, winner, turns, lam):
    """v[T+1, N, 4]: estimates of the win chances, absolute seats; m[T+1, N]: of the turns left.
    over, winner, turns [T, N]: what happened between decision t and t + 1.
    target_t = result if the game ended, else (1 - lam) estimate_(t+1) + lam target_(t+1)"""
    T = len(over)
    g, l = v[T], m[T]
    G, L = torch.empty_like(v[:T]), torch.empty_like(m[:T])
    result = torch.cat([torch.eye(4, device=v.device), torch.full((1, 4), 0.25, device=v.device)])
    for t in reversed(range(T)):
        end = over[t] > 0
        g = torch.where(end[:, None], result[winner[t].clamp(max=4).long()], (1 - lam) * v[t + 1] + lam * g)
        l = turns[t] + torch.where(end, 0.0, (1 - lam) * m[t + 1] + lam * l)
        G[t], L[t] = g, l
    return G, L


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--minutes", type=float, default=60)
    ap.add_argument("--slots", type=int, default=4096, help="games side by side")
    ap.add_argument("--steps", type=int, default=32, help="decisions per game between two updates")
    ap.add_argument("--batch", type=int, default=8192)
    ap.add_argument("--epochs", type=int, default=3)
    ap.add_argument("--lr", type=float, default=3e-4)
    ap.add_argument("--lr-end", type=float, help="the learning rate falls to this, by equal factors in equal times")
    ap.add_argument("--keep-minutes", type=float, default=60, help="keeps a copy of the network that often: min-60.pt ...")
    ap.add_argument("--lam", type=float, default=0.95)
    ap.add_argument("--entropy", type=float, default=0.01)
    ap.add_argument("--clip", type=float, default=0.2)
    ap.add_argument("--stop-kl", type=float, default=0.03, help="no more passes once the policy has moved by this much in one")
    ap.add_argument("--chance", type=float, default=0.25, help="positions before dice or wheel, per decision")
    ap.add_argument("--width", type=int, default=128)
    ap.add_argument("--layers", type=int, default=4)
    ap.add_argument("--threads", type=int, default=4)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--eval-minutes", type=float, default=5)
    ap.add_argument("--opponents", default="random,naive2,careful_slopes,careful_tree")
    ap.add_argument("--resume")
    o = ap.parse_args()

    run = HERE.parent / "runs" / time.strftime("ppo-%Y%m%d-%H%M%S")
    (run / "code").mkdir(parents=True)
    for f in HERE.glob("*.[ch]pp"): shutil.copy(f, run / "code")
    for f in HERE.glob("*.py"): shutil.copy(f, run / "code")
    from games import Games
    from match import match
    from net import Net

    def say(text):
        print(text, flush=True)
        with open(run / "log.txt", "a") as f: f.write(text + "\n")

    torch.manual_seed(o.seed)
    torch.set_num_threads(2)
    torch.set_float32_matmul_precision("high")
    net = Net(o.width, o.layers, o.width // 32).cuda()
    opt = torch.optim.AdamW(net.parameters(), lr=o.lr, eps=1e-5, weight_decay=0.0, fused=True)
    decisions = 0
    if o.resume:
        c = torch.load(o.resume, map_location="cuda", weights_only=True)
        net.load_state_dict(c["net"]); opt.load_state_dict(c["opt"]); decisions = c["decisions"]
        for group in opt.param_groups: group["lr"] = o.lr
    say(f"{run}\n{vars(o)}\n{sum(p.numel() for p in net.parameters())} parameters")
    env = Games(o.slots, o.seed, threads=o.threads)
    T, N = o.steps, o.slots
    amp = lambda: torch.autocast("cuda", torch.bfloat16)
    gpu = lambda x: torch.as_tensor(x).cuda()
    start, tested, kept, it, recent = time.time(), 0.0, 0.0, 0, []

    def save():
        # skipped: the turns of the players who can't move count in the length (not in the networks before 2026-12-28)
        torch.save(dict(net=net.state_dict(), opt=opt.state_dict(), config=net.config, decisions=decisions, skipped=True), run / "new.pt")
        (run / "new.pt").replace(run / "last.pt")

    def test():
        r = {h: match(net, h, seed=o.seed + 1000 * it + 7, threads=o.threads) for h in o.opponents.split(",")}
        say("   TEST, 25% = equal: " + "   ".join(f"{h} {100 * w:.1f}% ± {100 * e:.1f}" + (f" ({s} stopped)" if s else "") for h, (w, e, s, _) in r.items()))
        with open(run / "log.jsonl", "a") as f:
            f.write(json.dumps(dict(minutes=(time.time() - start) / 60, decisions=decisions, test={h: x[0] for h, x in r.items()})) + "\n")

    if o.eval_minutes < o.minutes: test()
    while time.time() - start < 60 * o.minutes:
        it += 1
        if o.lr_end:
            lr = o.lr * (o.lr_end / o.lr) ** min(1.0, (time.time() - start) / (60 * o.minutes))
            for group in opt.param_groups: group["lr"] = lr
        keep = {k: [] for k in "obs plays n who act logp v m after after_who turns over winner".split()}
        lengths, clock = [], time.time()
        for t in range(T + 1):
            obs, plays, n, who = gpu(env.obs), gpu(env.plays), gpu(env.n), gpu(env.who)
            with torch.inference_mode(), amp():
                u = net.trunk(obs)
                v, g = net.value(u)
                keep["v"].append(absolute(v.exp(), who)); keep["m"].append(net.turns(g))
                if t == T: break
                p = net.policy(u, plays, n)
                act = torch.multinomial(p.exp(), 1)[:, 0]
            env.step(act.cpu().numpy())
            new = dict(obs=obs, plays=plays, n=n, who=who, act=act, logp=p.gather(1, act[:, None])[:, 0], after=gpu(env.after),
                       after_who=gpu(env.after_who), turns=gpu(env.turns), over=gpu(env.over), winner=gpu(env.winner))
            for k, x in new.items(): keep[k].append(x.clone())
            lengths += env.length[env.over > 0].tolist()
        d = {k: torch.stack(x) for k, x in keep.items()}
        played = time.time() - clock
        G, L = targets(d["v"], d["m"], d["over"], d["winner"], d["turns"].sum(-1).float(), o.lam)
        G = G.clone(); L = L.clone()
        mine = lambda x: seen_by(x, d["who"])[..., 0]
        adv = (mine(G) - mine(d["v"][:T])).flatten()
        spread = adv.std()
        # Before the first wins there is nothing to learn: don't blow up rounding noise
        adv = (adv - adv.mean()) / spread.clamp(min=0.003)
        f = {k: d[k].flatten(0, 1).clone() for k in ("obs", "plays", "n", "act", "logp", "after")}
        goal, goal_l = seen_by(G, d["who"]).flatten(0, 1), L.flatten()
        # The positions just after the plays: only the value and the length are trained there
        aw = d["after_who"]
        goal_after = seen_by(G, aw % 4).flatten(0, 1)
        goal_after_l = (L - d["turns"][..., 0]).flatten()
        chance = (aw.flatten() != 255).nonzero()[:, 0]
        v_old = seen_by(d["v"][:T], d["who"]).flatten(0, 1)
        explained = 1 - (goal - v_old).var() / goal.var().clamp(min=1e-9)
        M, stats, moved = T * N, [], []
        for epoch in range(o.epochs):
            order = torch.randperm(M, device="cuda")
            extra = chance[torch.randint(len(chance), (int(M * o.chance),), device="cuda")]
            k = M // o.batch
            for i, j in zip(order.chunk(k), extra.chunk(k)):
                with amp():
                    u = net.trunk(torch.cat([f["obs"][i], f["after"][j]]))
                    v, g = net.value(u)
                    p = net.policy(u[:len(i)], f["plays"][i], f["n"][i])
                logp = p.gather(1, f["act"][i][:, None].long())[:, 0]
                ratio = (logp - f["logp"][i]).exp()
                a = adv[i]
                loss_p = -torch.min(ratio * a, ratio.clamp(1 - o.clip, 1 + o.clip) * a).mean()
                ent = -(p.exp() * p.masked_fill(p == -torch.inf, 0)).sum(-1).mean()
                loss_v = -(torch.cat([goal[i], goal_after[j]]) * v).sum(-1).mean()
                loss_l = -(net.two_hot(torch.cat([goal_l[i], goal_after_l[j]])) * g.log_softmax(-1)).sum(-1).mean()
                loss = loss_p + 0.5 * loss_v - o.entropy * ent + 0.1 * loss_l
                opt.zero_grad(); loss.backward()
                norm = torch.nn.utils.clip_grad_norm_(net.parameters(), 1.0)
                opt.step()
                kl = ((ratio - 1) - (logp - f["logp"][i])).mean()
                clipped = ((ratio - 1).abs() > o.clip).float().mean()
                stats.append(torch.stack([loss_p, loss_v, ent, loss_l, kl, norm, clipped, net.raw]).detach())
            moved.append(torch.stack(stats[-k:])[:, 4].mean().item())
            if moved[-1] > o.stop_kl: break
        decisions += M
        lp, lv, ent, ll, kl, norm, clipped, _ = torch.stack(stats).mean(0).tolist()
        raw = torch.stack(stats)[:, 7].max().item()
        if not np.isfinite(lp + lv + ll): say("not finite: stopped"); break
        recent = (recent + lengths)[-2000:]
        minutes = (time.time() - start) / 60
        row = dict(minutes=minutes, it=it, decisions=decisions, games=len(lengths), length=float(np.mean(recent)) if recent else None,
                   entropy=ent, policy=lp, clipped=clipped, kls=moved, raw=raw, value=lv, turns=ll, kl=kl, norm=norm, sec_play=played, sec_all=time.time() - clock, explained=explained.item(), adv=spread.item(), epochs=epoch + 1, lr=opt.param_groups[0]["lr"])
        with open(run / "log.jsonl", "a") as h: h.write(json.dumps(row) + "\n")
        if it % 20 == 1:
            say(f"{minutes:6.1f} min, {decisions / 1e6:7.1f}M decisions, {len(lengths):5} games ended, {np.mean(recent) if recent else 0:6.0f} throws each, "
                f"entropy {ent:.3f}, value loss {lv:.4f}, explained {explained.item():.2f}, policy loss {lp:.4f}, clipped {100 * clipped:.0f}%, kl {' then '.join(f'{x:.4f}' for x in moved)}, largest score {raw:.1f}, lr {opt.param_groups[0]['lr']:.1e}, {time.time() - clock:.1f} s ({played:.1f} playing)")
        if minutes - tested >= o.eval_minutes:
            save(); test(); tested = minutes
            if minutes >= kept + o.keep_minutes:
                kept = minutes
                shutil.copy(run / "last.pt", run / f"min-{minutes:.0f}.pt")
    save()
    if o.eval_minutes < o.minutes: test()
    say(f"END after {(time.time() - start) / 60:.1f} min")


if __name__ == "__main__":
    main()
