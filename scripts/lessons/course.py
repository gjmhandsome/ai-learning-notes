"""Subjects and exercise density for the introductory years."""
from calendar import monthrange
from datetime import date

SUBJECTS = {
    2018: (
        "Python 数据清洗与样本组织", "向量、矩阵与距离", "离散概率与描述统计",
        "导数、损失与一维优化", "NumPy 轴、形状与索引", "Pandas 表格与连接",
        "特征缩放与训练集统计量", "线性回归与残差诊断", "逻辑回归与决策阈值",
        "近邻、聚类与降维", "决策树与集成预测", "交叉验证与模型比较",
    ),
    2019: (
        "监督学习的目标与正则化", "多层感知机与激活函数", "反向传播与梯度检查",
        "小批量优化与动量", "TensorFlow 张量和计算图", "PyTorch 张量与自动微分",
        "卷积核与感受野", "池化、归一化与图像分类", "序列状态与循环网络",
        "LSTM、GRU 与梯度传播", "编码、解码与对齐", "训练预算与泛化诊断",
    ),
    2020: (
        "Unicode 与文本规范化", "分词、字符片段与子词", "倒排索引与文档检索",
        "朴素贝叶斯与文本分类", "共现、词向量与嵌入", "语言模型与困惑度",
        "循环编码器与序列标注", "注意力打分与掩码", "Transformer 位置与残差",
        "BERT 输入与掩码学习", "GPT 自回归解码", "文本生成与检索评估",
    ),
    2021: (
        "像素坐标与几何变换", "图像滤波与梯度", "特征图与卷积骨干",
        "候选框与目标检测", "语义分割与轮廓", "视觉数据增强与采样",
        "自监督预训练任务", "对比学习与表示质量", "图像与文字的联合检索",
        "视觉 Transformer 与图像块", "量化、剪枝与模型转换", "在线推理与模型部署",
    ),
}


def units(day: date) -> int:
    """Map the editorial sequence onto a month, including short Februarys.

    Four options are available in each lab. Long exercises and short checks
    alternate. Rotate the starting point monthly after the fixed pilot.
    """
    size = monthrange(day.year, day.month)[1]
    tail = {28: "12", 29: "122", 30: "1221" if day.month in (4, 9) else "1222", 31: "42312"}
    pattern = "13241231243123142312431231" + tail[size]
    offset = 7 * (day.month - 1) + 5 * (day.year - 2018)
    return int(pattern[(day.day - 1 + offset) % size])
