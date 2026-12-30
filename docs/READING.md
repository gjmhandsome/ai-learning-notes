# 技术时间线和阅读入口

以下日期用于约束课程的最早安排时间。论文以预印本首版日期为准，产品和工具以公开发布说明为准。示例用合成输入演示局部原理，不复现论文的训练规模或性能数字。

| 首次公开 | 阅读材料 | 对应主题 |
| --- | --- | --- |
| 2017-06-12 | [Attention Is All You Need](https://arxiv.org/abs/1706.03762) | 注意力、位置表示 |
| 2018-10-11 | [BERT](https://arxiv.org/abs/1810.04805) | 掩码目标 |
| 2020-05-22 | [Retrieval-Augmented Generation](https://arxiv.org/abs/2005.11401) | 检索与回答 |
| 2020-06-19 | [Denoising Diffusion Probabilistic Models](https://arxiv.org/abs/2006.11239) | 前向扩散、去噪 |
| 2020-10-06 | [Denoising Diffusion Implicit Models](https://arxiv.org/abs/2010.02502) | 采样轨迹 |
| 2020-10-22 | [Vision Transformer](https://arxiv.org/abs/2010.11929) | 图像块与序列表示 |
| 2021-02-26 | [CLIP 预印本](https://arxiv.org/abs/2103.00020) | 图文编码与相似度 |
| 2021-06-17 | [LoRA](https://arxiv.org/abs/2106.09685) | 低秩微调 |
| 2021-12-20 | [High-Resolution Image Synthesis with Latent Diffusion Models](https://arxiv.org/abs/2112.10752) | 潜变量与条件生成 |
| 2022-03-04 | [Training language models to follow instructions with human feedback](https://arxiv.org/abs/2203.02155) | 指令与偏好 |
| 2022-07-26 | [Classifier-Free Diffusion Guidance](https://arxiv.org/abs/2207.12598) | 引导与条件差分 |
| 2022-08-22 | [Stable Diffusion 公开发布](https://stability.ai/news-updates/stable-diffusion-public-release) | 从 9 月开始讨论推理 |
| 2022-10-06 | [ReAct](https://arxiv.org/abs/2210.03629) | 推理步骤、动作与环境反馈 |
| 2022-11-30 | [Introducing ChatGPT](https://openai.com/index/chatgpt/) | 从 12 月开始讨论多轮对话 |
| 2022-12-20 | [HyDE](https://arxiv.org/abs/2212.10496) | 假设文档与检索表示 |
| 2023-05-23 | [QLoRA](https://arxiv.org/abs/2305.14314) | 量化与低秩更新 |
| 2023-09-12 | [PagedAttention](https://arxiv.org/abs/2309.06180) | 推理缓存与分页管理 |
| 2024-01-17 | [LangGraph 发布说明](https://www.langchain.com/blog/langgraph) | 循环、状态与分支 |
| 2024-11-25 | [Model Context Protocol 发布说明](https://www.anthropic.com/news/model-context-protocol) | 从 12 月开始讨论协议 |

## 协议与工程实践

2024 年 12 月和 2025 年初的 MCP 练习使用 2024-11-05 版规范。阅读时可对照[初始化和版本协商](https://modelcontextprotocol.io/specification/2024-11-05/basic/lifecycle)、[工具](https://modelcontextprotocol.io/specification/2024-11-05/server/tools)、[资源](https://modelcontextprotocol.io/specification/2024-11-05/server/resources)及[提示模板](https://modelcontextprotocol.io/specification/2024-11-05/server/prompts)。练习只模拟其中的局部规则。
