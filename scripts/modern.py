"""A chronological collection of worked problems, 2022–26."""
from functools import lru_cache
from importlib import import_module

from scripts.lessons.course import units
from scripts.lessons.lab import select
from scripts.syllabus import selected_month

SUBJECTS = {
    2022: (
        "生成分布、采样与似然", "自编码器与潜变量", "生成对抗训练与样本覆盖",
        "扩散过程的前向加噪", "去噪目标与反向更新", "扩散采样的时间步与路径",
        "U-Net 的张量形状与条件注入", "潜空间扩散与图文对齐", "Stable Diffusion 推理拆解",
        "图像编辑、掩码与引导强度", "生成质量与样本多样性", "ChatGPT、对话上下文与反馈",
    ),
    2023: (
        "语言模型的词元概率与采样", "上下文窗口与提示设计", "嵌入检索与距离",
        "向量数据库和近似查询", "RAG 文本拆分与来源追溯", "检索排序与证据选择",
        "LangChain 组件与链式处理", "多轮问答与工具调用", "指令微调与训练样本",
        "LoRA、低秩更新与量化", "语言模型的离线评估", "检索问答系统的成本与延迟",
    ),
    2024: (
        "高级 RAG 的查询变换", "混合检索与多路融合", "重排、分组与去冗余",
        "长文档、层次索引与引文核对", "检索增强回答的误差分析", "Agent 的动作、观察与停止",
        "LangGraph 状态转换与归并", "检查点、回放与人工确认", "多智能体任务分解",
        "多智能体协作与独立复核", "工具接口与参数约束", "MCP 消息与能力协商",
    ),
    2025: (
        "Agent Engineering 的运行轨迹", "MCP 工具定义与结果处理", "MCP 资源、提示与客户端",
        "工具选择、并行与失败恢复", "上下文工程的长度与分配", "证据压缩与对话摘要",
        "Agent Memory 的写入与更新", "长期记忆的召回与过期", "AI 编程的代码定位",
        "补丁验证与自动化测试", "隔离评估、对照与回归", "多步任务的可靠性与预算",
    ),
    2026: (
        "AI 基础设施的显存账本", "推理服务的批处理与队列", "缓存复用与请求调度",
        "模型路由、吞吐和服务目标", "Agent 编排中的依赖图", "并行执行与资源配额",
        "工作流的持久化与恢复", "生产 AI 的延迟和故障分析", "灰度发布、监控与评测",
        "Agent 开发工具的事件协议", "本地调试与运行对比", "端到端容量规划与上线复核",
    ),
}


def topic(day):
    return SUBJECTS[day.year][day.month - 1]


def weight(day):
    return 10 * units(day)


@lru_cache(maxsize=60)
def problems(year, month):
    module = import_module(f"scripts.topics.y{year}")
    return module.MONTHS[month - 1]


@lru_cache(maxsize=24)
def grouped(year, month):
    """Keep the existing 2022–23 problems in order while grouping adjacent worked examples.

    Find balanced, nonempty groups. Breaking between two unrelated case setups is
    preferred over splitting the steps of a single question.
    """
    pool = problems(year,month)
    total = sum(selected_month(year,month).values())
    length = len(pool)
    if length < total:
        raise ValueError("A study section needs at least one exercise")
    # Cost is an integer, so ties and the resulting published boundaries are reproducible.
    max_width = (length + total-1)//total + 2
    previous = {0:(0,())}
    for slot in range(1,total+1):
        states = {}
        for begin,(value,breaks) in previous.items():
            for end in range(begin+1, min(length-(total-slot),begin+max_width)+1):
                penalty = ((end-begin)*total-length)**2
                if end < length and pool[end-1].setup==pool[end].setup:
                    penalty += 2*total**2
                candidate = value+penalty, breaks+(end,)
                if end not in states or candidate < states[end]:
                    states[end] = candidate
        previous = states
    cuts = previous[length][1]
    output = []
    for begin,end in zip((0,)+cuts,cuts):
        items = pool[begin:end]
        title,body = items[0].render()
        for ex in items[1:]:
            name,text = ex.render()
            body += f"\n\n#### {name}\n\n{text}"
        output.append((title,body))
    return tuple(output)


def sections(day, level):
    if day.year in (2022,2023):
        plan = selected_month(day.year,day.month)
        if plan.get(day) != level or not level:
            raise ValueError(f"Unexpected topic date: {day}")
        offset = sum(n for d,n in plan.items() if d < day)
        return list(grouped(day.year,day.month)[offset:offset+level])
    return select(day, level, problems(day.year, day.month))
