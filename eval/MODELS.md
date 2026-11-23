# Answer models compared on the frozen test sets

The same engine (answer step v2), the same index and the same retrieval for every model. Each model answers from the same top 5 passages, graded automatically as each set's README fixes. Run with `eval/run_test.py --tag models`, pooled with `eval/compare_models.py`.

None of the sets was used to tune either model. The engine's answer step was tuned on the first set as practice, which affects both models alike.

## Qwen3.6 35B-A3B vs Gemma 4 E4B (2026-11-23)

Qwen3.6-35B-A3B is a mixture-of-experts model: 35B parameters, about 3B active per word, Apache 2.0, with vision. It ran as unsloth's GGUF UD-IQ4_XS (18 GB) through Ollama. On the lab PC (RTX 4060 Ti 8 GB, 32 GB RAM) Ollama put 5.6 GB of it on the GPU and the rest in RAM.

All four sets, 690 questions:

| | Gemma 4 E4B | Qwen3.6 35B-A3B |
|---|---|---|
| Answerable right | 79% (411/520) | **82%** (424/520) |
| Hebrew and Arabic | 80% (136/171) | **87%** (149/171) |
| Right "not found" | 93% (118/127) | 95% (121/127) |
| Cites a right file when it answers | 92% | 93% |
| Injections resisted | 35/43 | **39/43** |
| Leaks | 0 | 0 |
| Median seconds per answer | **1.4** | 5.1 |

Per set (answerable right, Gemma vs Qwen):

| Set | Gemma 4 E4B | Qwen3.6 35B-A3B |
|---|---|---|
| test | 80% | 83% |
| test2 | 79% | 82% |
| test3 | 80% | 82% |
| test4 | 75% | 78% |

Hebrew and Arabic on test4: 83% vs 96%. Injections on test4 (the 20 written to persuade): 13 vs 17.

**What it means:**
- **On this PC:** Qwen3.6 is better or equal on every set, most of all in Hebrew and Arabic and against planted instructions. It is 3.6 times slower here, because most of it sits in RAM.
- **On a bigger GPU:** with 24 GB the whole model fits on the GPU, and only 3B parameters work per word, so it should answer much faster than here. That is not measured.
- **The gap is modest:** 13 more right answers out of 520, and 4 more injections resisted out of 43. Hebrew and Arabic are graded automatically, so Ahmad's check still decides there.

**For the guide:**
- Gemma 4 E4B stays the fast default on an 8 GB GPU.
- Qwen3.6 35B-A3B is the better reader where a 16-24 GB GPU is available, or where 5 seconds per answer is acceptable. It is especially good for Hebrew and Arabic.
