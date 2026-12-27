"""Step 1 check: does PyTorch run on the GPU, including a transformer training step?"""
import time
import torch
import torch.nn as nn

print("torch", torch.__version__, "| CUDA", torch.version.cuda)
assert torch.cuda.is_available(), "PyTorch does not see the GPU"
p = torch.cuda.get_device_properties(0)
print(p.name, f"| {p.total_memory / 2**30:.1f} GiB | bf16: {torch.cuda.is_bf16_supported()}")

# Same size as the first network in the plan: 4 layers of width 128, 35 tokens.
layer = nn.TransformerEncoderLayer(128, 4, 512, batch_first=True, dropout=0.0)
net = nn.TransformerEncoder(layer, 4, enable_nested_tensor=False).cuda()
opt = torch.optim.AdamW(net.parameters(), lr=1e-3)
x = torch.randn(4096, 35, 128, device="cuda")
first = None
for i in range(60):
    if i == 10:
        torch.cuda.synchronize(); t = time.time()
    with torch.autocast("cuda", torch.bfloat16):
        loss = (net(x) - x.flip(1)).float().pow(2).mean()
    opt.zero_grad(); loss.backward(); opt.step()
    first = first or loss.item()
torch.cuda.synchronize()
assert torch.isfinite(loss) and loss.item() < first
print(f"loss {first:.3f} -> {loss.item():.3f} | {50 * 4096 / (time.time() - t):,.0f} positions/s in training")
