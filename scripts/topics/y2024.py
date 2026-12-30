"""Advanced retrieval, state transitions, collaborative agents and MCP concepts."""
from .casebook import exercise as one, experiment as compare

JAN = (
    *compare("保留原问|补充同义改写|引入偏题检索","runs", """
[['d1','d4']]|用原始问题取得两份候选，相关集合为 d1 和 d2
[['d1','d4'],['d2','d1']]|第二种问法补回原来没找到的依据
[['d1','d4'],['d2','d1'],['d7','d8']]|第三种改写带回两份不相关材料
""", """
按首次出现合并|unique|['d1','d4'];['d1','d4','d2'];['d1','d4','d2','d7','d8']|保留原检索器给出的局部次序|跨查询的共同证据只保存一份|额外的候选会增加后续打分开销
新问法的独有贡献|sorted(set(runs[-1])-prior)|['d1','d4'];['d2'];['d7','d8']|单路结果都属于首次发现|只新增了一个文档键|新增数量不代表新增价值
已知相关材料召回|len(set(unique)&gold)/len(gold)|.5;1.;1.|原问的两项中只有一份命中|多问法覆盖了原来的盲点|已经全覆盖时再扩展没有边际召回
合并候选的精度|round(len(set(unique)&gold)/len(unique),3)|.5;.667;.4|基线中有一个无关项|补充相关材料提高了整体精度|偏题候选稀释后续上下文
""","""gold = {'d1','d2'}
unique = list(dict.fromkeys(k for run in runs for k in run))
prior = {k for run in runs[:-1] for k in run}"""),
    *one("original = {'model','cost','2023'}\nvariants = [{'model','price','2023'},{'cost','2024'},{'price','model'}]", """
保留查询中的年份约束|用数字词作为必须保留的筛选条件，检查改写是否换年或漏年|[i for i,q in enumerate(variants) if '2023' in q]|[0]
筛除冲突的限定词|同字段的新取值必须显式处理，不能把两个年份悄悄合并|[i for i,q in enumerate(variants) if '2024' in q]|[1]
对照改写增加的词项|取差集能区分补充概念和直接复用旧词|sorted(variants[0]-original)|['price']
核对实体词是否保留|将模型实体和费用意图分开约束，单有成本词无法确定目标|[i for i,q in enumerate(variants) if 'model' not in q]|[1]
容纳同义的成本表达|把价格与费用置于同一概念组，匹配任意成员即可保留意图|[bool(q & {'cost','price'}) for q in variants]|[True,True,True]
单独标出信息不完整的查询|缺少年份且没有冲突值时可以回填原约束，不能统一作冲突处理|[i for i,q in enumerate(variants) if not any(t.isdigit() for t in q)]|[2]
仅补回可继承约束|原有实体不变时用原问的年份补足第三条改写，再重新做检索|sorted(variants[2].union(t for t in original if t.isdigit()))|['2023','model','price']
"""),
)

FEB = (
    *compare("关键词优先|语义优先|两路等权","alpha", """
0.|归一化的词面得分与向量得分用凸组合融合，语义权重为零
1.|只用归一化后的向量得分
.5|两路得分具有相同权重
""", """
融合打分|scores|[1,.4,0];[.1,.8,1];[.55,.6,.5]|精确匹配的甲排在首位|丙的语义匹配最强|乙在两个通道都获得中等以上的支持
排序输出|order|[0,1,2];[2,1,0];[1,0,2]|词面没有交集的项被排到最后|完全切换通道会颠倒首尾|中间候选在折中策略下升至首位
头部优势|round(scores[order[0]]-scores[order[1]],2)|.6;.2;.05|当前第一名与第二名分差较大|语义第二名与第一名只差零点二|接近并列时应特别关注校准误差
两通道联合入围|sorted(i for i in order[:2] if text[i] and dense[i])|[0,1];[1];[0,1]|前两项都有非零语义信号|最高语义匹配未命中词面通道|等权下两个入围结果都有双路支持
""","""text, dense = [1,.4,0],[.1,.8,1]
scores = [round((1-alpha)*x+alpha*y,3) for x,y in zip(text,dense)]
order = sorted(range(3),key=lambda i:-scores[i])"""),
    *one("runs = [['a','b','c'],['b','d','a']]\nranks = [{x:i for i,x in enumerate(r,1)} for r in runs]", """
生成稀疏名次表|使用从一开始的名次，缺失项在该路中没有倒数贡献|[r.get('d') for r in ranks]|[None,2]
计算双路倒数排名和|使用小常数二展示 RRF，文档 b 在第二路位列第一|round(sum(1/(2+r['b']) for r in ranks),4)|.5833
核查单路入榜的结果|文档 c 只在第一路出现，应仅加一次平滑倒数|sum(1/(2+r['c']) for r in ranks if 'c' in r)|.2
执行名次融合|不需要原始打分的尺度可比，先用两个名次表排列候选|sorted(set(ranks[0]).union(ranks[1]),key=lambda x:-sum(1/(2+r[x]) for r in ranks if x in r))|['b','a','d','c']
解释平滑常数|把平滑项从二改到六十后，首位相对第三位的加权优势变小|[round((k+3)/(k+1),3) for k in (2,60)]|[1.667,1.033]
识别多通道共识|两路都召回的键可以在融合结果旁显示来源标签|sorted(set(ranks[0]).intersection(ranks[1]))|['a','b']
衡量候选并集规模|合并后需要重排的条数小于两路名次表长度之和|len(set(runs[0]+runs[1]))|4
"""),
)

MAR = (
    *compare("重排两项|重排四项|全量重排","limit", """
2|首轮按 a、b、c、d、e 返回，精排只重打头部
4|扩大交叉编码器的候选池，允许尾部材料前移
5|五份材料全部进入相同的重排器
""", """
候选精排顺序|order|['b','a'];['d','b','c','a'];['e','d','b','c','a']|局部交换不能找回未送入模型的文档|先前排第四的 d 获得最高分|真正高分的末项进入结果
前二命中数|len(set(order[:2]) & {'d','e'})|0;1;2|关键材料都在精排范围之外|多看两个候选仅找回一份证据|完整候选池让两份依据同时入选
四条一批的调用数|(limit+3)//4|1;1;2|小批次仍占用一次服务调用|填满第一批不增加调用数|第五项会触发额外不足一批的计算
""","""values = {'a':.1,'b':.6,'c':.3,'d':.8,'e':.9}
order = sorted('abcde'[:limit],key=values.get,reverse=True)"""),
    *one("ranked = [('A',1),('A',2),('B',3),('A',4),('C',5)]", """
找出原排序中的首个异源块|高分片段可能聚集在同一个父文档，先检查来源多样性|next(k for d,k in ranked if d!='A')|3
按来源保留首块|输入已经按相关性降序排列，使用第一次出现的片段代表文档|[k for i,(d,k) in enumerate(ranked) if d not in [x for x,_ in ranked[:i]]]|[1,3,5]
设置单文档上限|允许每个来源最多贡献两个块，可以保留一部分局部互补证据|[k for i,(d,k) in enumerate(ranked) if sum(x==d for x,_ in ranked[:i])<2]|[1,2,3,5]
统计同源拥挤|第一文档占了五个位置中的三个，可结合查询类型决定是否分组|sum(d=='A' for d,k in ranked)/len(ranked)|.6
比较前缀和分组后的覆盖|原结果只看前三块将遗漏最后一个来源|sorted({d for d,k in ranked[:3]})|['A','B']
建立父文档索引|把相同文档的片段位置收集起来，便于回到来源上下文|{d:[i for x,i in ranked if x==d] for d,_ in ranked}|{'A':[1,2,4],'B':[3],'C':[5]}
优先追加同源相邻片段|根据片段编号寻找首项的下一段，避免把远处的同源内容当成连续证据|[i for d,i in ranked if d=='A' and i==ranked[0][1]+1]|[2]
限制展开后的预算|每个分组最多填入两条候选时，实际容量还取决于来源内的候选数|sum(min(2,sum(x==d for x,i in ranked)) for d in {'A','B','C'})|4
"""),
)

APR = (
    *compare("细块引用|回到父章节|扩展到邻块", "keep", """
[2]|查询命中第 2 号片段，单独把它交给生成器
[0,1,2,3]|父章节由前四个相邻片段构成
[1,2,3]|只扩展目标的前一个与后一个片段
""", """
载入词元合计|sum(width[i] for i in keep)|40;160;130|单个片段有较低的上下文成本|父章节一并带回前置定义和额外文字|局部展开比整章少用三十个位置
证据完整率|len(needed.intersection(keep))/len(needed)|.5;1;1|仅命中结论会缺失紧邻的前提|父章节同时包含前提和结论|邻接扩展在这里也能覆盖两者
无关上下文开销|sum(width[i] for i in keep if i not in needed)|0;80;50|只看额外开销会忽略缺少前提的问题|整章中的头尾加起来占去一半预算|后一块虽相邻但未被标注为必需
能否在限制内给足依据|needed.issubset(keep) and sum(width[i] for i in keep)<=140|False;False;True|预算够用却没有齐全的材料|证据齐全却无法整体装入|此处可同时满足长度与证据要求
""","""width = [30,40,40,50,20]
needed = {1,2}"""),
    *compare("准确引用|少引一项|越界引文","span", """
(3,7)|原文为十二个字符，标注证据在区间三到七
(4,7)|自动生成的片段起点偏后一位
(3,14)|生成的右端点超过原始文档上界
""", """
原文坐标是否合法|0<=a<b<=12|True;True;False|左右边界都在文件内|合法坐标仍然可能漏掉信息|切片会静默截短，需要先检查上界
与标注交叠长度|max(0,min(b,7)-max(a,3))|4;3;4|完整引文覆盖四个字符|较小交集表明开头缺字|完整覆盖也不能证明引用位置合法
原文切片的实际长度|len('abcdefghijkl'[a:b])|4;3;9|字符数等于声称的区间宽度|少掉的字符不能靠格式化补回|声明长度十一，底层只返回九个字符
""","a,b = span"),
    *one("parents = {'a':'s1','b':'s1','c':'s2'}\nhits = ['b','a','c']", """
按首个命中排序章节|子块按检索得分到达，父章节继承首次出现的顺序|list(dict.fromkeys(parents[k] for k in hits))|['s1','s2']
恢复章节内部的原始顺序|证据的展示应按原文顺序，示例用键的字母序对应文档次序|sorted(k for k in hits if parents[k]=='s1')|['a','b']
"""),
)

MAY = (
    *compare("未检索到|取到未使用|证据使用完整","found, used", """
set(),set()|回答要求证据 A 和 B，检索器没有命中
{'A','B'},{'A'}|资料齐全但回答只引用其中一条
{'A','B','C'},{'A','B'}|召回还包括没有被采纳的干扰项
""", """
检索端缺口|sorted(gold-found)|['A','B'];[];[]|先检查索引覆盖和查询表达|证据本已可用，扩大召回不能直接修复|额外候选不会降低对已知材料的覆盖
生成端漏用|sorted((gold & found)-used)|[];['B'];[]|没有可用材料时不能把失误全归给生成器|缺少的依据可以从现有上下文补回|回答已使用两条关键依据
已取未用的非目标材料|sorted(found-gold-used)|[];[];['C']|没有候选时也没有冗余开销|尚未使用的 B 仍是必要证据|筛掉干扰项可节省后续词元
双重满足的证据率|len(gold & found & used)/len(gold)|0;.5;1|端到端流程没有交付任何证据|一半证据完成了从召回到引用的路径|两条标注证据都被正确传递
""","gold = {'A','B'}"),
    *one("retrieved, cited = {'a','b'}, {'a','c'}", """
识别未提供的引文|在限定只能引用给定材料的任务里，回答指向候选集外的文档需要人工复核|sorted(cited-retrieved)|['c']
"""),
)

JUN = (
    *compare("拿到答案|需要观察|耗尽预算","status, budget", """
'complete',2|Agent 的最近一次工具观察已满足结束条件
'open',2|任务还需要补充资料，且有剩余调用额度
'open',0|任务没有完成但调用额度已用尽
""", """
路由决策|decision|'return';'lookup';'stop'|优先交付现有结果，不继续发出请求|在下一步之前明确提出待查问题|退出时报告未满足的条件
预留下一次调用|budget-int(decision=='lookup')|2;1;0|结束路径不应误扣工具配额|调度动作时预先占用一份预算|防止产生负数余额
是否需要外部观察|decision=='lookup'|False;True;False|完整答案不再依赖工具|动作要等返回值才能继续规划|没有预算时也不能编造观察结果
""","decision = 'return' if status=='complete' else 'lookup' if budget>0 else 'stop'"),
    *compare("同一查询反复出现|补全参数后再查|改换信息源","calls", """
[('find','a'),('find','a'),('find','a')]|只读工具在状态没有变化时重复收到相同输入
[('find','a'),('find','a/2022'),('find','a/2023')]|改写检索工具的筛选条件以对照年份
[('find','a'),('open','a'),('cite','a')]|同一文档键被交给不同职责的步骤
""", """
动作签名数量|len(set(calls))|1;3;3|在无新信息时可以触发停机检查|工具名相同也可能表示不同问题|只比较参数会混淆查找和引用
相邻重复计数|sum(x==y for x,y in zip(calls,calls[1:]))|2;0;0|连续重复比偶尔重访更值得检查|年份条件改变消除了精确重复|工具间交接是正常的步骤转换
使用的工具种类|len({name for name,arg in calls})|1;1;3|工具种类少本身不能证明停滞|单一工具可以完成多轮有用探索|流程包含发现、读取和引用三个环节
"""),
)

JUL = (
    *compare("直接结束|调用检索|进入复核","answer, enough", """
'blue',True|用纯函数模拟 LangGraph 条件边，答案与依据齐全
'',False|当前没有候选答案或支持材料
'blue',False|已有候选输出却缺少足够证据
""", """
下一节点|node|'end';'search';'review'|同时满足输出和证据条件才可结束|回到信息收集节点补充依据|把缺少支持的答案交给复核节点
允许直接展示|bool(answer and enough)|True;False;False|向最终用户交付经过验证的内容|空字符串不能被误当成有用答案|存在输出不能替代证据检查
额外访问队列|[node] if node!='end' else []|[];['search'];['review']|终态不应意外地产生下一次调度|只加入确定的检索分支|将复核节点留在队列便于暂停和恢复
""","node = 'end' if answer and enough else 'review' if answer else 'search'"),
    *compare("追加记录|重复交付|记录修订","update", """
[('b',2)]|状态中已有键 a，用新键追加另一条观察
[('a',1)]|执行恢复后再次收到相同观察
[('a',3)]|同一键的观察有新版本，采用后写覆盖示例
""", """
简单列表拼接|base+update|[('a',1),('b',2)];[('a',1),('a',1)];[('a',1),('a',3)]|拼接保留两个事件的顺序|重复交付会让同一观察出现两次|事件日志可以保留修订前后的两个值
按键合并状态|dict(base+update)|{'a':1,'b':2};{'a':1};{'a':3}|不同键可以在一个快照中共存|重复相同值不会扩大快照|需要明确哪一个版本更新才能安全覆盖
反向归并的结果是否相同|dict(base+update)==dict(update+base)|True;True;False|不相交的键在这里可以任意归并|相同键值对交换顺序不改变结果|有冲突的写入依赖顺序，不能任意并发合并
再次应用更新|dict(base+update+update)==dict(base+update)|True;True;True|按键更新对相同载荷可重复执行|重复回放得到相同的最终映射|具有幂等性仍不意味着满足交换律
""","base = [('a',1)]"),
    *one("trace = ['plan','read','review','read','review','end']", """
找出回边经过的位置|把复核后回到读取节点的跳转单独记录，便于限制循环次数|[i for i in range(len(trace)-1) if trace[i:i+2]==['review','read']]|[2]
复核节点的停止条件|同一节点可以有多个后继，实际轨迹分别走了补读和结束两条边|[b for a,b in zip(trace,trace[1:]) if a=='review']|['read','end']
核查活动节点的执行次数|终点哨兵只代表停止，不把它当作一次模型调用|sum(n!='end' for n in trace)|5
恢复时应保存的后缀|假定已在第一次复核之后保存检查点，续跑从下一次读取开始|trace[3:]|['read','review','end']
定位最后一次取证|按实际执行位置找到最晚的读取步骤，以便和最终答案引用相连|max(i for i,v in enumerate(trace) if v=='read')|3
"""),
)

AUG = (
    *compare("未提交结果|结果已入账|复核未通过","saved, allowed", """
False,True|假设写入操作具有稳定的任务键，尚未记录成功回执
True,True|同一任务键的回执已持久化
False,False|本次操作需要人工许可，目前未获批准
""", """
检查点后的处理方式|action|'reconcile';'reuse';'pause'|先查下游是否已执行，不能把缺少回执等同未执行|从检查点取回原结果即可|在需要许可的边界前暂停
是否要先读取外部执行状态|action=='reconcile'|True;False;False|查账可避免重复生效|已有可信持久回执时无需再查|未经授权不进入调用路径
是否能把节点标作成功|action=='reuse'|False;True;False|回执尚未确认前不提交成功状态|已知结果可直接续到下游|人工等待不能记作成功
""","action = 'reuse' if saved else 'reconcile' if allowed else 'pause'"),
    *one("log = [(1,'queued'),(2,'running'),(3,'review'),(4,'done')]", """
按版本读取快照|取不晚于指定版本的最后一个已记录状态，避免引入未来信息|max(s for s in log if s[0]<=3)| (3,'review')
定位首个待处理事件|检查点只覆盖序号二之前及本身，恢复时跳过已经应用的前缀|next(item for item in log if item[0]>2)|(3,'review')
检测重复序号|版本冲突会使事件回放产生歧义，先检查键的唯一性|len({i for i,s in log})==len(log)|True
检查连续的事件序列|示例按一递增分配序号，核对相邻差能发现中间漏项|[b[0]-a[0] for a,b in zip(log,log[1:])]|[1,1,1]
提取人工复核轨迹|记录需要判断的状态序号，便于后续定位输入和签收记录|[i for i,s in log if s=='review']|[3]
截取已执行的前缀|构造审核前的输入用例时，只回放当时已知的状态|[s for i,s in log if i<3]|['queued','running']
终态之后的异常事件|明确完结记录后不应再追加运行事件，重新打开应另设迁移规则|log[next(i for i,x in enumerate(log) if x[1]=='done')+1:]|[]
"""),
)

SEP = (
    *compare("串行研究|两路并行|单路阻塞","times, together", """
[5,8],False|两个角色先后处理同一报告的不同章节，汇总另需三分钟
[5,8],True|两个角色有独立资源，可以同时开始并行工作
[5,20],True|第二路因材料不足需要更多处理时间
""", """
交付耗时|elapsed+3|16;11;23|两个工作时长加汇总时长|汇总必须等较慢的分支结束|并行无法掩盖最慢角色的瓶颈
总工作量|sum(times)+3|16;16;28|只有一个活动角色时与墙上时间相等|并行减少交付等待，总工作量不变|慢任务会同时增加总负担与耗时
相对串行节省的时间|sum(times)-elapsed|0;5;5|串行基线没有并发节省|短支路被长支路覆盖|即使慢分支更长，节省仍受短分支约束
可参与最终合并的时刻|[sum(times[:i+1]) if not together else t for i,t in enumerate(times)]|[5,13];[5,8];[5,20]|第二个角色在前一任务结束后才开始|较早到达的结果可以先做格式检查|先到的分支需要等待较长的同步间隔
""","elapsed = max(times) if together else sum(times)"),
)

OCT = (
    *compare("独立一致|存在分歧|共享单一证据","answers, sources", """
['A','A','A'],['x','y','z']|三位复核者给出同一结论，所引材料各不相同
['A','B','A'],['x','y','z']|第二位复核者依据另一来源提出不同判断
['A','A','A'],['x','x','x']|三份看似一致的意见实际都引用同一文档
""", """
多数票大小|max(Counter(answers).values())|3;2;3|全员同意可优先进入事实核对|两票形成多数，仍需保留另一种意见|高度一致可能只是重复了同一错误
独立来源数量|len(set(sources))|3;3;1|多个来源有助于交叉核实，但仍需核查相互依赖|分歧可能来自资料时效性差异|把重复引用合并后只留下一份证据
支持 A 的不同材料|len({s for a,s in zip(answers,sources) if a=='A'})|3;2;1|按来源去重之后仍有三份支持|少数意见对应的来源没有支持 A|三票只能算一个独特出处
需要升级的条件|len(set(answers))>1 or len(set(sources))<2|False;True;True|在这套规则中已经满足最低复核要求|意见冲突需要解释争议点|证据过于集中时需要补充独立材料
""","from collections import Counter"),
    *compare("完全交接|缺少出处|接收方未确认","evidence, ack", """
['p1','p4'],True|撰写角色交付两个引文及结论，审阅者已确认收到
[],True|接收方收到了结论，但没有任何引用
['p1'],False|已有依据，尚未收到对方的接收确认
""", """
交付包字段是否齐全|bool(evidence)|True;False;True|提交复核时可以定位两个来源|收到消息只能说明通路可达|内容完整与交接成功需要分别跟踪
能否进入复核|bool(evidence and ack)|True;False;False|材料和确认条件都具备|应补全引文再继续|先确认接收方是否已开始处理
可执行的下一步|route|'review';'supply';'confirm'|进入独立核查|退回发起方补充材料|使用相同交接标识确认处理状态
""","route = 'supply' if not evidence else 'review' if ack else 'confirm'"),
    *one("review = {1:'ok', 2:'conflict', 3:'ok'}", """
只转交有冲突的章节|将有争议的部分送给裁决者，其他内容保持已确认状态|[k for k,v in review.items() if v=='conflict']|[2]
严格的发布门槛|每个必需章节都通过复核才允许发布，不能以多数章节合格代替|all(review.get(i)=='ok' for i in (1,2,3))|False
"""),
)

NOV = (
    *compare("正确参数|未知枚举|多传字段","args", """
{'sort':'date','limit':5}|定义一个只读查找操作，排序与数量必须显式给出
{'sort':'time','limit':5}|调用者传入未在约定中声明的排序名称
{'sort':'score','limit':3,'extra':True}|严格模式拒绝多余字段
""", """
枚举约束|args.get('sort') in ('date','score')|True;False;True|日期属于已声明的排序方式|近义词无法代替精确定义的接口值|排序合法不代表整包有效
额外字段集合|sorted(set(args)-{'limit','sort'})|[];[];['extra']|键集合与接口一致|错误值不能靠键集合检查发现|多出的标记应在调用之前处理
综合验证|set(args)=={'sort','limit'} and args['sort'] in ('date','score') and type(args['limit']) is int and 1<=args['limit']<=10|True;False;False|只把检查通过的参数送入实际工具|应提示可选值，保留其他正确字段|严格模式要求去除接口不识别的键
"""),
    *one("catalog = {'find':{'limit','q'}, 'read':{'doc'}, 'list':set()}", """
查找带查询参数的操作|按契约中的字段名筛选候选，只能作为后续工具选择的第一步|sorted(k for k,v in catalog.items() if 'q' in v)|['find']
避免误把空参数集当成未注册|无参操作的字段集为空，仍可在注册表中找到它|'list' in catalog and not catalog['list']|True
标注未知操作|调用名为 open 时，不能默默改调名称相近的 read|catalog.get('open') is None|True
识别必填项缺口|只提供查询文本时，按本例契约还需补一个上限参数|sorted(catalog['find']-{'q'})|['limit']
按名称稳定生成工具清单|排序可以消除注册顺序对模板快照的影响|sorted(catalog)|['find','list','read']
检查签名冲突|相同的参数集合并不一定说明功能相同，先计算不同集合的个数|len({frozenset(v) for v in catalog.values()})|3
生成最小字段投影|将运行日志中的追踪字段分离，只传递目标操作接受的参数|{k:v for k,v in {'doc':7,'trace':'x'}.items() if k in catalog['read']}|{'doc':7}
"""),
)

DEC = (
    *compare("MCP 初始化请求|MCP 初始化通知|MCP 工具发现","msg", """
{'jsonrpc':'2.0','method':'initialize','id':1}|截取初始化请求的路由字段，省略完整协商参数
{'jsonrpc':'2.0','method':'notifications/initialized'}|客户端在初始化响应之后发出就绪通知
{'jsonrpc':'2.0','method':'tools/list','id':2}|在服务端声明工具能力后请求清单
""", """
识别有无请求标识|'id' in msg|True;False;True|请求和响应通过同一标识关联|通知不要求响应，不应为它分配待回执槽位|后续请求使用另一个关联键
读取方法名|msg['method']|'initialize';'notifications/initialized';'tools/list'|协商阶段使用初始化方法|就绪通知与最初的请求名不同|列出工具与执行工具是两种操作
本地调度类别|kind|'handshake';'notification';'discovery'|先完成版本和能力协商|只更新本地会话阶段|清单可能有多页，需处理后续游标
""","kind = {'initialize':'handshake','notifications/initialized':'notification','tools/list':'discovery'}[msg['method']]"),
    *compare("仅有资源|工具能力为空对象|支持清单变动通知","caps", """
{'resources':{}}|MCP 服务端只声明资源读取能力
{'tools':{}}|工具能力键存在，但没有给出清单通知选项
{'tools':{'listChanged':True},'prompts':{}}|服务端声明两种能力并支持工具清单变更通知
""", """
可否发起工具发现|'tools' in caps|False;True;True|资源能力不足以推断存在可调用工具|空对象仍然是有效的工具能力声明|可以按协商结果读取工具列表
是否声明工具清单变化|caps.get('tools',{}).get('listChanged',False)|False;False;True|未声明工具就没有该项协商结果|不能把工具的存在误解为自动刷新能力|收到相应通知后应重新获取列表
选择发现方法|sorted(k+'/list' for k in caps if k in {'tools','resources','prompts'})|['resources/list'];['tools/list'];['prompts/list','tools/list']|资源目录和工具目录分开维护|不要为未协商的能力发起请求|提示模板和工具可分别发现
"""),
    *one("events = ['initialize','response','notifications/initialized','tools/list']", """
检查初始化顺序|客户端先收到服务端响应，再通知初始化完成|events.index('response')<events.index('notifications/initialized')|True
检查业务请求位置|在此串行样例里先结束协商，再发出工具发现请求|events.index('tools/list')>events.index('notifications/initialized')|True
切分协商轨迹|把初始化消息单独保存为测试夹具，便于复现状态机的开头|events[:events.index('notifications/initialized')+1]|['initialize','response','notifications/initialized']
过滤不需要回执的事件|本例按方法前缀剔除通知，响应也不进入请求队列|[s for s in events if s!='response' and not s.startswith('notifications/')]|['initialize','tools/list']
统计重复握手|一个连续会话里不重复发送初次初始化请求，重连另行分段|events.count('initialize')|1
识别通知的位置|通知不会引入新请求标识，但仍要保留在按时间排序的调试记录中|[i for i,s in enumerate(events) if s.startswith('notifications/')]|[2]
检查会话结束前的可见动作|最后一项只是列出可用工具，尚不能据此声称工具已执行|'tools/call' in events|False
列出协商之后的操作|仅统计就绪通知之后实际出现的方法名，用于验证客户端调用顺序|events[events.index('notifications/initialized')+1:]|['tools/list']
"""),
)
MONTHS = [JAN,FEB,MAR,APR,MAY,JUN,JUL,AUG,SEP,OCT,NOV,DEC]
