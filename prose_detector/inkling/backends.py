"""One detector per process. Both engines stop after the third core visit."""

import os
import time
from pathlib import Path


class Apple:
    def __init__(self, root, weights):
        import mlx.core as mx
        import mlx_lm
        from mlx_lm.utils import load_model

        self.mx = mx
        self.metadata = {
            "mlx": mx.__version__,
            "mlx_lm": mlx_lm.__version__,
            "gpu": mx.device_info()["device_name"],
        }
        mx.set_memory_limit(70 << 30)
        mx.set_cache_limit(8 << 30)
        model, _ = load_model(root, lazy=True)
        net = self.net = model.model.language_model
        net.eval()
        net.freeze()
        mx.eval(net.parameters())
        if net.args.loop_core != range(6, 18):
            raise ValueError("Unexpected Inkling loop layout")
        net.layers = net.layers[:18]
        self.params = {k: mx.array(w) for k, w in weights.items()}
        self.layers = [net.layers[i].self_attn for i in (15, 17)]

    def __call__(self, batch):
        import numpy as np

        mx, net, p = self.mx, self.net, self.params
        base = [layer.o_proj for layer in self.layers]
        calls = [0, 0]

        def projection(i):
            def project(x):
                calls[i] += 1
                y = base[i](x)
                d = x.astype(mx.float32) @ p[f"A{i}"] @ p[f"B{i}"]
                return y + (d * 2).astype(y.dtype)

            return project

        try:
            for i, layer in enumerate(self.layers):
                layer.o_proj = projection(i)
            x = mx.array(batch, dtype=mx.int32)
            z = net._run_loop(net.embed(x), [None] * 42, None)[0].astype(mx.float32)
            if calls != [3, 3]:
                raise RuntimeError("Incorrect projection count")
            z = z * mx.rsqrt(mx.maximum(mx.mean(z * z, axis=-1, keepdims=True), 1e-12))
            return np.array((z @ p["readout"] + p["bias"])[:, :, 0])
        finally:
            for layer, proj in zip(self.layers, base):
                layer.o_proj = proj

    def peak(self):
        return self.mx.get_peak_memory() / 2**30


class Spark:
    def __init__(self, root, weights):
        import ctypes

        import psutil

        if ctypes.CDLL(None).prctl(41, 1, 0, 0, 0) != 0:
            raise RuntimeError("Could not opt out of huge pages for this process")
        os.environ["HF_DEACTIVATE_ASYNC_LOAD"] = "1"
        os.environ["USE_HUB_KERNELS"] = "0"
        import torch
        import transformers
        from transformers import AutoConfig, Inkling2LoopForConditionalGeneration

        self.torch = torch
        if not torch.cuda.is_available() or not torch.cuda.is_bf16_supported():
            raise RuntimeError("This backend requires BF16 CUDA support")
        if psutil.virtual_memory().available < 84 * (1 << 30):
            raise RuntimeError("Need 84 GiB available before CPU conversion")
        torch.cuda.set_per_process_memory_fraction(0.58)
        torch.zeros(1, device="cuda:0")
        torch.cuda.synchronize()
        self.metadata = {
            "torch": torch.__version__,
            "cuda": torch.version.cuda,
            "gpu": torch.cuda.get_device_name(),
            "transformers": transformers.__version__,
        }
        config = AutoConfig.from_pretrained(root, local_files_only=True)
        if hasattr(config, "quantization_config"):
            del config.quantization_config
        model, info = Inkling2LoopForConditionalGeneration.from_pretrained(
            root,
            config=config,
            device_map={"": "cpu"},
            dtype=torch.bfloat16,
            local_files_only=True,
            use_kernels=False,
            attn_implementation="eager",
            output_loading_info=True,
        )
        for key in ("missing_keys", "mismatched_keys", "error_msgs"):
            if info.get(key):
                raise RuntimeError(f"{key} during conversion")
        net = self.net = model.model.language_model.eval().requires_grad_(False)
        if len(net.layers) != 24:
            raise ValueError("Unexpected layer count")
        net.layers = net.layers[:18]
        del model
        import gc

        gc.collect()

        class HostMLP(torch.nn.Module):
            def __init__(self, block):
                super().__init__()
                self.block = block

            def forward(self, x):
                return self.block(x.cpu()).to(x.device)

        # Keep the six prefix expert blocks in host memory on the GB10.
        host = []
        for layer in net.layers[:6]:
            host.append(layer.mlp)
            layer.mlp = torch.nn.Identity()
        for layer in net.layers:
            layer.to("cuda:0")
            torch.cuda.synchronize()
            time.sleep(4)
            for _ in range(60):
                pressure = Path("/proc/pressure/memory").read_text().splitlines()[1]
                if float(pressure.split()[1].split("=")[1]) < 0.6:
                    break
                time.sleep(1)
            else:
                raise RuntimeError("Persistent memory pressure during transfer")
        net.to("cuda:0")
        for i, block in enumerate(host):
            net.layers[i].mlp = HostMLP(block).eval()
        torch.cuda.empty_cache()
        torch.set_num_threads(4)
        p = self.params = {
            k: torch.tensor(v, device="cuda") for k, v in weights.items()
        }

        class Projection(torch.nn.Module):
            def __init__(self, base, i):
                super().__init__()
                self.base = base
                self.a, self.b = p[f"A{i}"], p[f"B{i}"]

            def forward(self, x):
                y = self.base(x)
                return y + (x.float() @ self.a @ self.b * 2).to(y.dtype)

        for i, j in enumerate((15, 17)):
            proj = net.layers[j].self_attn.o_proj
            proj.linear = Projection(proj.linear, i)

    def __call__(self, batch):
        torch, p = self.torch, self.params
        visits = []

        class StopCore(Exception):
            pass

        def capture(layer, args, output):
            visits.append(output)
            if len(visits) == 3:
                raise StopCore()

        with torch.no_grad():
            hook = self.net.layers[17].register_forward_hook(capture)
            try:
                self.net(input_ids=torch.tensor(batch, device="cuda"), use_cache=False)
            except StopCore:
                pass
            finally:
                hook.remove()
            if len(visits) != 3:
                raise RuntimeError("Incorrect number of recurrent visits")
            z = visits[-1].float()
            z = z * torch.rsqrt(z.square().mean(-1, keepdim=True).clamp_min(1e-12))
            return (z @ p["readout"] + p["bias"]).squeeze(-1).cpu().numpy()

    def peak(self):
        return self.torch.cuda.max_memory_allocated() / 2**30
