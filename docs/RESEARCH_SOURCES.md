# Sources

All read on 27 December 2026.

## Document

- AICTE, *Model Curriculum for UG Degree Course in Computer Science and Engineering: Artificial Intelligence and Data Science (AI&DS)*, 2021. <https://aicte.gov.in/sites/default/files/CS%20(AIDS).pdf>. 157 pages. SHA-256 `2b60b80659a47056f5465ae55fa525b6d7447fbcd3981f4d28a72b6675d83dcc`.

## Models

Parameter counts and licences were read through the public Hugging Face interface (`https://huggingface.co/api/models/<name>`, field `safetensors.total`) and from the files in Ollama (`ollama show`).

| Model | Page | Parameters on Hugging Face |
|---|---|---:|
| Qwen3.5 2B (used) | <https://huggingface.co/Qwen/Qwen3.5-2B> | 2,274,069,824 |
| Granite 4.0 Micro | <https://huggingface.co/ibm-granite/granite-4.0-micro> | 3,402,836,480 |
| Llama 3.2 3B Instruct | <https://huggingface.co/meta-llama/Llama-3.2-3B-Instruct> | 3,212,749,824 |
| Phi-4 mini Instruct | <https://huggingface.co/microsoft/Phi-4-mini-instruct> | 3,836,021,760 |
| Not allowed: Qwen3.5 4B | <https://huggingface.co/Qwen/Qwen3.5-4B> | 4,659,865,088 |
| Not allowed: Gemma 4 E2B | <https://huggingface.co/google/gemma-4-E2B-it> | 5,123,178,051 |
| Not allowed: Gemma 3n E2B | <https://huggingface.co/google/gemma-3n-E2B-it> | 5,439,438,272 |

- Ollama library, sizes and tags: <https://ollama.com/library/qwen3.5/tags>, <https://ollama.com/library/embeddinggemma/tags>, <https://ollama.com/library/granite4/tags>, <https://ollama.com/library/llama3.2/tags>, <https://ollama.com/library/phi4-mini/tags>
- Prompt memory of the model server (`--cache-ram`, default 8192 MiB): help text of `llama-server` in Ollama 0.40.26, and <https://github.com/ggml-org/llama.cpp/pull/16391>

## The company

- Reducate.ai: <https://reducate.ai>, <https://reducate.ai/for-university/>
- CodingPro: <https://codingpro.online>, <https://codingpro.online/ai_campus/>, <https://codingpro.online/for_colleges/>, partner campuses: <https://codingpro.online/campus/>
- Planto: <https://planto.ai>, Centre of Excellence: <https://planto.ai/centre-of-excellence/>, Enterprise Knowledge Agent: <https://planto.ai/planto-os/products/enterprise-knowledge-agent/>
- The Assignment Book, 27 December 2026

### Where the websites differ from the Assignment Book

| Assignment Book | Website on 27 December 2026 |
|---|---|
| Coding Pro: Centres of Excellence, B.Tech, AI enabled campus | Also BCA, B.Sc, BBA, B.Com and MBA. Ten partner universities in six states |
| Centres of Excellence belong to Coding Pro | The detailed offer (three labs, 160 seats, with HP) is on planto.ai |
| Numbers of reach are not given | codingpro.online says 50K+ students and 15+ institutions, reducate.ai says 300k+ learners and 500+ institutions. They probably count different things |

## Universities

293 entries in `university_research/sources.csv`. Shared sources: UGC register of State Private Universities, UGC defaulter list, NIRF 2025 engineering tables.
