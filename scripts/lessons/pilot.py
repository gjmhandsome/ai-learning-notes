"""Python fundamentals. The worked examples are synthetic, reproducible checks."""

WEEK = (
    (
        ("用缺失标记保护零值", """一次小批量读到四个分数，其中一项缺失。先决定平均值的分母。零分仍是一次有效观测，因此应检查身份 `is not None`。直接写 `if score` 会把零分也滤掉，让均值从 0.5 升到 0.75。

```python
scores = [0.0, None, 0.5, 1.0]
observed = [s for s in scores if s is not None]
assert len(observed) == 3
assert sum(observed) / len(observed) == 0.5
```

如果整批都缺失，返回缺失标记或交给上游拦截。把空批的均值写成零会混淆缺失和表现较差两种情况。"""),
    ),
    (
        ("按首个分隔符拆开标签和正文", """语料每行以标签开头，正文也可能带冒号。`partition` 只在第一次出现分隔符时切开，并保留中间项供检查。

```python
line = "question: train: 08:30"
label, sep, text = line.partition(":")
assert sep and label == "question"
assert text.strip() == "train: 08:30"
```"""),
        ("区分缺少分隔符和空正文", """只看最后一项，`"news"` 和 `"news:"` 的结果都是空串。把这两类错误分开统计，前者先查输入格式，后者先查采集内容。

```python
def diagnose(line):
    label, sep, body = line.partition(":")
    if not sep:
        return "missing separator"
    if not label.strip():
        return "empty label"
    return "ok" if body.strip() else "empty body"

assert diagnose("news") == "missing separator"
assert diagnose("news:  ") == "empty body"
assert diagnose(":ok") == "empty label"
```"""),
        ("保留清洗前的行号以便回查", """先编号再过滤，跳过坏行后，编号仍能指回原始文件。下面选中的是源文件第 1、3 行。

```python
rows = ["news: a", "?", "news: b"]
index = [(i, row) for i, row in enumerate(rows, 1) if ":" in row]
assert [i for i, _ in index] == [1, 3]
```"""),
    ),
    (
        ("用切片遍历不等长的小批量", """五条样本、每批两条。让起点以批大小递增，最后一次切片自然截断。将各批平铺回去，就能验证有没有重排或遗漏。

```python
ids = list(range(5))
width = 2
batches = [ids[i:i + width] for i in range(0, len(ids), width)]
assert list(map(len, batches)) == [2, 2, 1]
assert [i for batch in batches for i in batch] == ids
```"""),
        ("尾批如何改变总体损失", """若三个批次的均值为 0、0、1，直接平均得到 1/3。最后一批只有一个样本，按样本等权汇总应得 1/5。下面用每批的总损失代替均值累积。

```python
losses = [[0, 0], [0, 0], [1]]
total = sum(map(sum, losses))
size = sum(map(len, losses))
assert total / size == 0.2
```"""),
    ),
    (
        ("从词频表读取重复次数", """短句中同一个词出现两次，集合只能保留它是否出现。需要次数时可以用 `Counter`，查不到的词返回 0。

```python
from collections import Counter

counts = Counter("red fox red".split())
assert (counts["red"], counts["fox"], counts["owl"]) == (2, 1, 0)
```"""),
        ("切换到按文档计数", """若问题是有几篇文章提到某个词，先在每篇内部去重，再跨文档累加。`red` 共出现三次，文档频率只有二。

```python
from collections import Counter

df = Counter()
for doc in ["red red", "fox red", "fox"]:
    df.update(set(doc.split()))
assert df == {"red": 2, "fox": 2}
```"""),
        ("显式决定同频词的编号顺序", """给词分配列号时可按词频降序，再用词面升序打破并列。这样交换输入顺序也不会把两个同频词的特征列互换。

```python
def rank(counts):
    return sorted(counts, key=lambda w: (-counts[w], w))

assert rank({"red": 2, "fox": 2, "owl": 3}) == ["owl", "fox", "red"]
assert rank({"red": 2, "fox": 2}) == rank({"fox": 2, "red": 2})
```"""),
        ("冻结训练词表，给未见词留一个位置", """若每读到一个验证词就扩张词表，编码维度会变化。这里保留编号 0，既能追踪未知词比例，又能维持训练时的列号。

```python
vocab = {"fox": 1, "red": 2}
codes = [vocab.get(w, 0) for w in "red owl fox".split()]
assert codes == [2, 0, 1]
assert len(vocab) == 2
```"""),
    ),
    (
        ("让混淆矩阵的每一行独立更新", """`[[0] * 2] * 2` 重复引用同一个内层列表，改动一行会影响另一行。按真实标签选行、预测标签选列时，用推导式分别分配每一行。

```python
table = [[0] * 2 for _ in range(2)]
for truth, pred in [(0, 1), (1, 1), (1, 1)]:
    table[truth][pred] += 1
assert table == [[0, 1], [0, 2]]
assert table[0] is not table[1]
```

自检时将所有格子相加，结果应等于参与统计的样本数 3。"""),
    ),
    (
        ("先检查标签和预测的长度", """普通 `zip` 在最短输入耗尽时停止。若两条预测恰好都对，而第三条标签没有对应预测，直接比较会给出虚高的准确率。

```python
truth, pred = [1, 0, 1], [1, 0]
assert len(list(zip(truth, pred))) == 2
assert len(truth) != len(pred)  # 这一批应拒绝评分
```"""),
        ("等长也要核对样本键", """两个文件行数相同，但排序方式可能不同。假设每个文件内的样本键已验重，用键对齐后再评分。

```python
truth = {"a": 1, "b": 0}
pred = {"b": 0, "a": 1}
assert truth.keys() == pred.keys()
correct = sum(truth[key] == pred[key] for key in truth)
assert correct / len(truth) == 1
```"""),
    ),
    (
        ("为洗牌使用独立的随机数生成器", """在数据切分函数内部创建生成器，其他代码调用全局随机源就不会改变此处的采样序列。固定输入和运行环境后，可以复查两次切分是否一致。

```python
from random import Random

def shuffled(ids, seed):
    result = list(ids)
    Random(seed).shuffle(result)
    return result

ids = list(range(8))
assert shuffled(ids, 17) == shuffled(ids, 17)
assert ids == list(range(8))
```"""),
        ("分别验证集合互斥与样本守恒", """检查交集能找出两组共用的键，却发现不了遗漏。用多重集合额外比较切分前后的键，重复次数意外变化也能被捕捉。

```python
from collections import Counter

ids = [7, 4, 3, 9, 8]
train, valid = ids[:3], ids[3:]
assert set(train).isdisjoint(valid)
assert Counter(train + valid) == Counter(ids)
```"""),
        ("同一实体的多条记录要一起移动", """预测从未见过的用户时，按行划分可能让同一用户进入两组。先选择整组用户，再把各行映射回组别。这里验证组占一半用户，却只占三分之一的记录。

```python
owners = ["u1", "u2", "u1"]
held_out = {"u2"}
valid = [i for i, u in enumerate(owners) if u in held_out]
train = [i for i, u in enumerate(owners) if u not in held_out]
assert (train, valid) == ([0, 2], [1])
```"""),
    ),
)

# Additional variants make a different editorial split possible when the
# monthly plan is changed. The seven original lessons stand on their own.
EXTENSIONS = (
    (
        ("将全缺失输入保留为缺失", """在做除法前检查有效计数。调用者能根据 `None` 判断是否需要重采样。

```python
def mean_or_none(values):
    valid = [x for x in values if x is not None]
    return sum(valid) / len(valid) if valid else None

assert mean_or_none([None, None]) is None
assert mean_or_none([None, 0]) == 0
```"""),
        ("给缺失率单独留一个指标", """只存均值时，一条有效记录和一百条有效记录可能给出同一个数字。以原始条数为分母，单独记录缺失率。

```python
scores = [None, 0.0, None, 1.0]
assert sum(x is None for x in scores) / len(scores) == 0.5
```"""),
        ("在归约前识别非有限数", """浮点数 `nan` 和 `inf` 都会通过身份检查。如果采集端还可能输出此类值，对数值列追加有限性判断。

```python
from math import isfinite

values = [None, float("nan"), 0.0, float("inf")]
assert [x for x in values if x is not None and isfinite(x)] == [0.0]
```"""),
    ),
    (
        ("限制标签集合，保留未知类别供复核", """格式正确的标签也可能是拼写错误。把超出白名单的标签单列，不与缺少冒号混在一起。

```python
labels = {"news", "question"}
seen = {x.partition(":")[0].strip() for x in ["news: a", "new: b"]}
assert seen - labels == {"new"}
```"""),
    ),
    (
        ("整批模式应报告舍弃量", """如果下游只能消费等长批次，用余数明确记录未交付的样本数。下一轮重新洗牌可降低固定尾部持续丢失的风险。

```python
full_batches, dropped = divmod(13, 4)
assert (full_batches, dropped) == (3, 1)
```"""),
        ("无须物化整个数据源的分批方法", """对迭代器重复取固定上限的元素。最后一次取到空列表时结束，输入条数恰好整除时也不会多交付一批。

```python
from itertools import islice

stream = iter(range(6))
batches = list(iter(lambda: list(islice(stream, 3)), []))
assert batches == [[0, 1, 2], [3, 4, 5]]
```"""),
    ),
    (),
    (
        ("从对角线复算准确率", """在类别顺序一致的方阵里，行列索引相等表示预测正确。按全部样本数归一化。

```python
table = [[3, 1], [2, 4]]
correct = sum(row[i] for i, row in enumerate(table))
assert correct / sum(map(sum, table)) == 0.7
```"""),
        ("行和给出各类真实样本的数量", """保持真实类别在行轴，计算每行的命中比例。第二类有六个样本，其中四个命中，低于第一类的 3/4。

```python
table = [[3, 1], [2, 4]]
assert [r[i] / sum(r) for i, r in enumerate(table)] == [3/4, 4/6]
```"""),
        ("列和给出模型预测的类别分布", """将矩阵转置后按行加总，即可发现两类预测是否均衡。此例两类都预测了五次，实际样本量为四和六。

```python
table = [[3, 1], [2, 4]]
assert [sum(col) for col in zip(*table)] == [5, 5]
```"""),
    ),
    (
        ("在创建字典前查找重复键", """直接用字典收集预测会静默覆盖同名记录。先查看出现多次的键，就能返回具体样本编号。

```python
from collections import Counter

pairs = [("a", 0), ("a", 1), ("b", 1)]
counts = Counter(key for key, value in pairs)
assert [key for key, count in counts.items() if count > 1] == ["a"]
```"""),
        ("双向集合差定位错配", """两个集合可同时存在缺失和多余的键。分别求差，便于判断是补跑遗漏样本，还是排查意外合并的预测文件。

```python
truth = {"a", "b"}
pred = {"a", "c"}
assert (truth - pred, pred - truth) == ({"b"}, {"c"})
```"""),
    ),
    (
        ("固定切分清单抵御原始文件重排", """随机种子相同而输入顺序发生变化时，抽中的行号未必对应相同的对象。把键名单随切分版本一起保存。

```python
saved = {"q", "s"}
reload_ids = ["s", "r", "q", "p"]
assert [i for i in reload_ids if i in saved] == ["s", "q"]
```"""),
    ),
)
