# Connectivity notebooks

These Jupyter notebooks probe **individual engines**. They are not the product.

- Film / chat / boards: [docs/08-workflow.md](../../docs/08-workflow.md) and http://localhost:5173  
- Engine routing: `curl -s http://localhost:8000/health/slots`

See [docs/01-quickstart.md](../../docs/01-quickstart.md).

| Notebook | Probe |
|----------|--------|
| `01_test_lm_studio.ipynb` | LM Studio `:1234` (default local LLM) |
| `02_test_comfyui.ipynb` | ComfyUI `:8188` |
| `03_test_gemini.ipynb` | Older Gemini probe. Not the cloud image/video path |
| `google-ai-studio-gemini-test.ipynb` | Google AI Studio image + Gemini Omni video (cloud defaults) |
| `04_test_deepagents.ipynb` | Deep Agents smoke |
| `05_test_full_pipeline.ipynb` | Coordinator e2e (uses mock tools unless you change env) |

Cloud image default is Gemini (`nano_banana_2`). Cloud video default is Gemini Omni (`gemini_omni`), not Veo. OpenRouter Seedance and GPT Image 2 remain explicit overrides. Hybrid still uses local stills and local video.
