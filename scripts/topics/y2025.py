"""Trace analysis, tooling contracts, memory management and code-assistant evaluation."""
from .casebook import exercise as one, experiment as compare

JAN = (
    *compare("直接完成|失败重试|人工暂停","events", """
['plan','invoke','ok','done']|把一次只读查询拆成计划、调用、回执和完成
['plan','invoke','error','invoke','ok','done']|第一次调用给出暂时性失败，随后得到有效结果
['plan','review','paused']|动作尚待审核，没有开始实际执行
""", """
尝试与完成的区别|events.count('invoke')|1;2;0|一次任务只发生了一次外部读取|两次调用仍然只交付一个结果|人工等待时间不能作为工具执行时间
额外尝试量|max(0,events.count('invoke')-1)|0;1;0|首个动作不算作重试|第一条失败之后的动作计入重试开销|未启动时不能得到负的重试次数
交付证据|'ok' in events and events[-1]=='done'|True;True;False|回执与终态共同证明本例的读取成功|历史报错不会抹掉最终的成功回执|暂停需要保留进度，但不能宣布完成
"""),
    *compare("顺序跨度|重叠跨度|嵌套跨度","spans", """
[(0,4),(4,9)]|每个执行跨度取左闭右开区间，两个步骤恰好首尾衔接
[(0,6),(3,9)]|分别记录两条并行工具调用的起止刻度
[(0,9),(3,6)]|第二段是第一段内部的子操作
""", """
记录时长之和|sum(b-a for a,b in spans)|9;12;12|没有重叠时各段时长可以直接相加|并行分支的累计工时会大于实际经过时间|嵌套子步骤可能被重复计量
同时被两个跨度占用的刻度|len(covered[0]&covered[1])|0;3;3|共享边界时刻不代表并行|重合部分占用三段离散时间|完整子跨度均落在父级区间
首段独占时间|len(covered[0]-covered[1])|4;3;6|第一段四个时间单位都独占|第二段启动之后不再独占|扣除子调用后得到父级自身的执行量
""","covered = [set(range(a,b)) for a,b in spans]"),
)

FEB = (
    *compare("MCP 文本结果|工具明确报错|协议层错误","reply", """
{'id':3,'result':{'content':[{'type':'text','text':'ready'}]}}|只保留 JSON-RPC 响应中需要判断的几个字段
{'id':3,'result':{'content':[{'type':'text','text':'bad range'}],'isError':True}}|服务成功处理请求，但工具无法满足输入范围
{'id':3,'error':{'code':-32601,'message':'Method not found'}}|协议分发阶段没有找到方法
""", """
结果分类|kind|'ok';'tool_error';'rpc_error'|结构有效且没有工具错误标志|正常的响应结构也可能包着一次工具失败|没有工具结果时先处理协议错误
可提取文本|[r['text'] for r in result.get('content',[]) if r.get('type')=='text']|['ready'];['bad range'];[]|按内容块类型读取文本|错误说明可以辅助修正参数，不能当业务数据|协议错误消息位于另一字段
关联响应诊断码|reply.get('error',{}).get('code')|None;None;-32601|请求标识用于对应原调用，不承担诊断用途|工具的错误标志独立于协议层错误码|按约定的错误码定位方法路由问题
可否传递给结果消费者|kind=='ok' and bool(result.get('content'))|True;False;False|有实际内容时才进入这里的文本消费逻辑|业务错误应当先走恢复路径|协议分发失败时工具可能从未执行
""","""result = reply.get('result',{})
kind = 'rpc_error' if 'error' in reply else 'tool_error' if result.get('isError') else 'ok'"""),
    *one("schema = {'required':['path'],'properties':{'path':{'type':'string'},'limit':{'type':'integer'}}}", """
从输入模式读取必需字段|在构造工具提示时，把必填属性和可选属性分开呈现|sorted(schema['required'])|['path']
找出可选数量参数|只根据这个简化输入模式求字段差集，不尝试实现完整 JSON Schema|sorted(schema['properties'].keys()-set(schema['required']))|['limit']
核对必填项声明|检查必填键能否在当前工具清单的参数说明中找到，便于提示生成|set(schema['required']).issubset(schema['properties'])|True
生成简洁的参数签名|按名称排序显示字段及类型，完整验证仍由模式校验器负责|sorted((k,v['type']) for k,v in schema['properties'].items())|[('limit','integer'),('path','string')]
"""),
)

MAR = (
    *compare("资源读取|模板获取|工具执行","method, params", """
'resources/read',{'uri':'notes://intro'}|MCP 客户端读取已发现的笔记资源
'prompts/get',{'name':'outline','arguments':{'topic':'ML'}}|请求一个服务端定义的提示模板
'tools/call',{'name':'sum','arguments':{'values':[2,3]}}|调用带有结构化输入的计算工具
""", """
请求所属能力|method.partition('/')[0]|'resources';'prompts';'tools'|读取资料使用资源能力|获取提示属于模板操作|实际运行工具需要先发现可用签名
定位请求目标|params.get('uri',params.get('name'))|'notes://intro';'outline';'sum'|资源通过 URI 定位，示例使用自定义方案|按已注册模板的名称选择|名称只在相应服务的工具域内解析
参数字段列表|sorted(params.get('arguments',{}))|[];['topic'];['values']|资源地址已经写入 uri 字段|模板实参在这里提供字符串主题|工具的数组参数需要按输入模式检查
"""),
    *one("pages = [{'items':['p','q'],'nextCursor':'c2'}, {'items':['r']}]", """
保留不透明游标|分页位置由服务端指定，客户端应原样传递它，不自行递增编号|pages[0].get('nextCursor')|'c2'
识别末页|简化的响应省略下一页游标时结束遍历|pages[-1].get('nextCursor') is None|True
合并已读取的条目|按接收顺序处理多页结果，避免后一次响应覆盖前一次清单|[x for p in pages for x in p['items']]|['p','q','r']
统计请求成本|一个小清单也可能需要多次往返，页数单独作为指标|len(pages)|2
仅对后续请求携带游标|第一页没有前一个响应，不能把空字符串当作默认游标|[{}]+[{'cursor':p['nextCursor']} for p in pages[:-1]]|[{}, {'cursor':'c2'}]
检查分页是否原地循环|重复游标可能造成客户端在同一个位置反复请求|len({p.get('nextCursor') for p in pages})==len(pages)|True
确认页边界没有相同键|若同步期间清单发生变化，可用键集合交集检查重叠|set(pages[0]['items']).isdisjoint(pages[1]['items'])|True
定位条目所在页|调试时保存游标之外的本地页序号，方便重放出错位置|next(i for i,p in enumerate(pages,1) if 'r' in p['items'])|2
"""),
)

APR = (
    *compare("可重试超时|输入不合法|调用已成功","code, attempts", """
408,1|假定操作可安全重试，客户端收到一次超时响应
422,1|服务端返回确定性的输入约束失败
200,2|第二次调用已经返回成功
""", """
本地恢复分支|route|'retry';'correct';'finish'|在剩余次数内安排有界重试|原参数重复发送仍会遇到同一问题|接到成功回执就应终止重试路径
下一次调度等待|2**(attempts-1) if route=='retry' else None|1;None;None|示意指数退避的第一个时间单位|修正参数前不安排重复调用|成功后不应遗留退避计时器
当前可用的重试名额|3-attempts if route=='retry' else 0|2;0;0|总次数上限三包含首次请求|需人工或上游修复时冻结调用额度|保留的执行记录不会触发额外尝试
可以复用本次工具结果|route=='finish'|False;False;True|超时没有提供可用的返回值|错误信息应当作为诊断材料|确认成功后才将输出交给依赖步骤
""","route = 'finish' if code==200 else 'retry' if code==408 and attempts<3 else 'correct'"),
    *compare("无依赖任务|依赖已完成|前置失败","parents, ok", """
set(),set()|读取公开说明是计划中的独立操作
{'read'},{'read'}|摘要步骤需要之前的材料读取成功
{'read','verify'},{'read'}|最终汇总依赖资料和核实两步，当前只成功读取
""", """
仍需等待的依赖|sorted(parents-ok)|[];[];['verify']|根任务可直接进入就绪队列|成功标记满足当前节点全部依赖|不能把已开始核查等同于核查成功
准入判断|parents.issubset(ok)|True;True;False|空依赖集合是任意集合的子集|已满足所有直接前置条件|先选恢复策略，再决定等待还是终止
前置完成比例|len(parents & ok)/len(parents) if parents else None|None;1.;.5|无依赖节点不参与按比例的等待统计|完整输入允许调度后续步骤|完成一半的条件也不能发起全量汇总
"""),
    *one("delays = [1,2,4,8]\nbudget = 6", """
累计退避的时间上限|将每一次预定等待都计入总预算，避免重试消耗整条请求时限|sum(delays)|15
能容纳的退避段数|按原定顺序只能承担前两段，仍需另给网络操作留执行时间|max(i for i in range(5) if sum(delays[:i])<=budget)|2
"""),
)

MAY = (
    *compare("常规上下文|超长工具结果|紧急回答预留","observation, reserve", """
150,200|假定窗口可用一千个词元，系统约束与当前问题占三百
620,200|一次工具返回大量日志，生成预留不变
150,550|需要较完整的答复，扩大输出预算
""", """
可用于历史的净余额|balance|350;-120;0|还可保留若干早期轮次|单是必要内容就已超过窗口|输入与输出正好占满窗口
能完整保留的百词元轮次|max(0,balance)//100|3;0;0|只装载完整回合时尚有零散剩余|删尽历史也不能解决本次超载|不再插入额外示范
工具输出必须压缩的下限|max(0,-balance)|0;120;0|先确认预算充分，再考虑是否有压缩必要|至少移除一百二十个词元才能装入|到达边界时并未产生负余额
""","balance = 1000-300-observation-reserve"),
    *one("items = [('policy',90,True),('recent',70,False),('question',50,True),('extra',40,False)]", """
标出不可裁剪段落|把规则与当前问题列为必选，注意这只是示例中的编辑策略|[k for k,n,keep in items if keep]|['policy','question']
核算最低可行窗口|先加总必选段落，在资源不足时明确请求扩容或缩短输入|sum(n for k,n,keep in items if keep)|140
列出可替换段的总容量|评估删掉全部可选内容能否化解超额，再决定是否调用摘要器|sum(n for k,n,keep in items if not keep)|110
在固定余量里筛选候选|按一百八十的输入上限，只有四十单位的附加说明可以完整放入|[k for k,n,keep in items if not keep and n<=180-140]|['extra']
保持入选内容的原文顺序|先选取合规片段，再按原始位置拼装，防止颠倒提问与约束|[k for k,n,keep in items if keep or k=='extra']|['policy','question','extra']
计算完整段落的保留比例|段落数量和词元比例需要分开报告，长段对实际空间影响更大|sum(1 for k,n,keep in items if keep or n<=40)/len(items)|.75
识别最大可压缩项|只从允许调整的段落中选择最长者，防止删掉不能替换的约束|max((n,k) for k,n,keep in items if not keep)|(70,'recent')
测量截断压力|用原始总需求除以输入上限，超过一意味着无损拼装不可行|round(sum(n for k,n,keep in items)/180,3)|1.389
留出格式分隔符|若三项内容之间各需两个位置，应在选段前将四个位置划给结构标记|180-140-2*(3-1)|36
强制约束位置检查|合并历史之后仍应能找到用户最新问题，不能依赖最后一个数组元素|next(i for i,(k,n,keep) in enumerate(items) if k=='question')|2
"""),
)

JUN = (
    *compare("逐句摘录|遗漏限制|加入新数字","summary", """
{'limit:8','region:east','v:2'}|将原文的三条事实抽成可比对的键值
{'limit:8','v:2'}|摘要保留了数字，却没有保留适用地区
{'limit:12','region:east','v:2'}|摘要改写了请求数量上限
""", """
未被保留的事实|sorted(facts-summary)|[];['region:east'];['limit:8']|在此抽取粒度上全部事实仍可回查|丢失范围词会扩大读者理解的适用面|原值缺失提示需要回到原始片段
未经支持的事实|sorted(summary-facts)|[];[];['limit:12']|摘要没有引入额外声明|遗漏问题不会被新增检查发现|额外数字说明发生了实质性改写
可追溯事实比例|round(len(summary & facts)/len(summary),3)|1;1;.667|摘要中的每一项都能追溯|精度为一仍有可能漏掉关键条件|三项中只有两项来自原材料
能否替代原始约束|summary==facts|True;False;False|键值一致只是最小检查，还需核实上下文|遗漏限定时保留原文比直接替换更合适|冲突数值应进入重新核对队列
""","facts = {'limit:8','region:east','v:2'}"),
    *one("turns = [(1,60),(2,80),(3,50),(4,90)]\ncutoff = 2", """
分离旧轮次|用序号而非数组位置划分摘要区间，跨批恢复时仍可识别边界|[i for i,n in turns if i<=cutoff]|[1,2]
保留最新原文|最近的两轮仍按原文拼接，减少当前问题中的称谓和指代丢失|sum(n for i,n in turns if i>cutoff)|140
计算摘要后文本量|用三十个词元替代原来的一百四十个旧词元，再接上原始近况|30+sum(n for i,n in turns if i>cutoff)|170
计算绝对节约量|只扣除被替换段落的原始大小，后续轮次在差值中会相互抵消|sum(n for i,n in turns if i<=cutoff)-30|110
"""),
)

JUL = (
    *compare("新建偏好|更新偏好|过时写入","incoming", """
('mode',1,'brief')|记忆表已有语言偏好，现在收到独立的新键
('lang',3,'zh')|用户带来版本号更高的语言偏好
('lang',1,'fr')|后台慢任务带回旧版本的语言提取结果
""", """
版本准入|accept|True;True;False|不存在旧版本时允许首次写入|递增版本能够替换旧值|拒绝旧版本避免异步覆盖
写入后的有效值|value if accept else prior[1]|'brief';'zh';'en'|新键保留自身的首个值|当前查询应读到最新显式偏好|原值不能被迟到的提取任务改掉
键的总数|len(set(memory).union([key]))|2;1;1|增加了一个独立的记忆槽位|更新同一键不会增加记录数|过时输入不创建新的并行偏好
保留的版本号|max(version,prior[0])|1;3;2|首次写入从版本一开始|记忆表的当前版本前移|拒绝写入仍要向调用方返回已知版本
""","""memory = {'lang':(2,'en')}
key, version, value = incoming
prior = memory.get(key,(0,None))
accept = version>prior[0]"""),
    *one("notes = [('task','format',1),('user','tone',2),('run','scratch',3)]", """
筛选跨任务偏好|本例只有标作用户范围的数据能够随用户跨任务复用|[k for scope,k,v in notes if scope=='user']|['tone']
运行结束后的保留集合|执行期间的临时草稿在本次运行结束后退出可见集合|[k for scope,k,v in notes if scope!='run']|['format','tone']
区分同名的任务属性|将范围和键组成联合索引，避免多种上下文共用一个裸键|('task','format') in {(s,k) for s,k,v in notes}|True
查看最近的写入|这里将递增的第三列作为事件序号，仅在同一条时间轴内比较|max(notes,key=lambda n:n[2])[1]|'scratch'
最小化摘要的输入|只带入当前请求明确需要的两个键，省去不相关的运行草稿|[v for s,k,v in notes if k in {'tone','format'}]|[1,2]
核对临时数据占用|按记录类型分开计数，为清理逻辑准备可复核预期|sum(s=='run' for s,k,v in notes)|1
拒绝未定义的范围|将可用的三种范围写入接口契约，越界属性需停止合并|set(s for s,k,v in notes)<={'task','user','run'}|True
按类型恢复索引|重建范围内的键列表时保留排序，以便比较回放前后的内容|sorted((s,k) for s,k,v in notes)|[('run','scratch'),('task','format'),('user','tone')]
检查是否有冲突版本|同一个复合键若对应多个事件，应有明确的覆盖或合并规则|len({(s,k) for s,k,v in notes})==len(notes)|True
显式检索语言约束|找不到对应记忆时返回缺失标记，不能把其他偏好解释为语言要求|next((v for s,k,v in notes if k=='lang'),None)|None
抽取早期上下文快照|重放到第二条事件后只允许读取不晚于该时刻的记忆|[k for s,k,v in notes if v<=2]|['format','tone']
"""),
)

AUG = (
    *compare("刚写入|过期边界|超过时限","now", """
10|示意一条在第十分钟写入的记忆，有效期二十分钟
30|按左闭右开时间区间处理过期边界
48|查询时距写入已经三十八分钟
""", """
可用判断|start<=now<expires|True;False;False|写入瞬间已经生效|到期时刻不再纳入候选|旧信息需重新核对后才能使用
剩余有效分钟|max(0,expires-now)|20;0;0|完整寿命尚未消耗|恰好没有可用余量|负值需要截断，避免误当成倒计时
衰减权重|round(2**(-(now-start)/10),3)|1;.25;.072|新鲜度从单位权重开始|软衰减还有非零权重，必须独立执行过期检查|极低分值仍然不能替代有效期限制
过期多久|max(0,now-expires)|0;0;18|仍在有效区间内|过期判定为真但逾期时长为零|可按逾期长度决定清理顺序
""","start,expires = 10,30"),
    *one("rows = [('pref',29,.9),('note',40,.7),('task',50,.6)]", """
先按时效再按语义选择|查询时刻为三十，最高语义分的记录已经过期，先剔除它再选首项|max((r for r in rows if r[1]>30),key=lambda r:r[2])[0]|'note'
"""),
)

SEP = (
    *compare("精确符号|文件名查询|多处引用","needle", """
'parse_config'|编程助手按函数名定位配置解析代码
'config.py'|问题中只给出配置模块的文件名
'config'|用户只提供一个通用词，需要进一步缩小范围
""", """
候选位置|hits|[0,2];[0];[0,1,2]|定义和测试都出现了完整符号|文件名把候选限制在一个模块内|通用词把文档也带入候选
命中的定义位置|[i for i in hits if rows[i][1].startswith('def ')]|[0];[0];[0]|区分定义与调用可以减少无关上下文|确认文件中存在目标定义再继续|不能把包含同名关键词的文档当成实现
测试文件数|sum(rows[i][0].startswith('test_') for i in hits)|1;0;1|测试中给出一处可参考的使用方式|文件名查询未自动覆盖测试路径|宽松匹配同时提取了测试和说明文件
是否需要二次筛选|len(hits)>1|True;False;True|先把实现源和测试分成两组|此构造输入中定位结果已经唯一|词义宽泛时增加符号限定可以减少歧义
""","""rows = [('config.py','def parse_config():'),('guide.md','config notes'),('test_io.py','parse_config()')]
hits = [i for i,(p,s) in enumerate(rows) if needle in p or needle in s]"""),
    *compare("命中第一行|命中中间|命中末行","line", """
1|读取七行文件，返回目标行上下各两行作为上下文
4|代码位置用从一开始的行号表示
7|候选落在文件最后一个可读位置
""", """
窗口起点|lo|1;2;5|左边界被钳制到文件起始位置|向前保留两行便于理解局部变量|最后一行的前导上下文仍然充足
窗口闭区间终点|hi|3;6;7|还能保留后续的两行代码|结束坐标指向窗口最后一行|不得继续读取文件末尾之外的位置
换成 Python 切片|list(range(1,8))[lo-1:hi]|[1,2,3];[2,3,4,5,6];[5,6,7]|起始下标减一，右端点保持不变|对照实际行号检查五行是否齐全|末行保留下来且没有多余空行
窗口内局部索引|line-lo|0;2;2|首元素就是目标|局部偏移可用于高亮符号|高亮位置可能不在裁剪后的物理中心
""","lo,hi = max(1,line-2),min(7,line+2)"),
    *one("locations = [('src/core.py',10),('src/core.py',12),('tests/test_core.py',21)]", """
合并同文件邻近锚点|两个命中相距两行，可以共用一个上下文窗口减少重复输入|locations[1][1]-locations[0][1]|2
保留测试来源|把检索出的实现与对应测试分别放入上下文，避免只看到当前行为|[line for path,line in locations if path.startswith('tests/')]|[21]
"""),
)

OCT = (
    *compare("纯新增|小幅修订|大范围替换","added, removed", """
5,0|补丁为边界情况新增五行断言
6,4|替换一个小函数的参数检查
50,50|重写一段与原实现行数相同的代码
""", """
净行数变化|added-removed|5;2;0|没有删除行，净增量等于新增量|新实现只比原来多两行|净变化为零也可能涉及大量逻辑
审阅行数|added+removed|5;10;100|新增测试也需核对预期是否合理|被删掉的逻辑同样会影响行为|需要分块审查旧约束是否保留
删除占比|removed/(added+removed)|0;.4;.5|纯新增不必检查被移除的分支|删除内容可能对应早期的容错路径|一半改动是删除，适合先核对对照测试
优先拆分判断|added+removed>40|False;False;True|阈值是本例的审查策略，仍要检查行为|局部补丁可由一组针对性测试覆盖|大补丁优先按独立功能拆解
"""),
    *compare("保持通过|新增失败|跳过测试","new", """
['ok','ok','ok']|修改前有一项已知失败
['fail','ok','ok']|原功能的回归与旧错误修复同时发生
['ok','skip','ok']|测试执行器跳过了原先失败的用例
""", """
新回归位置|[i for i,(a,b) in enumerate(zip(old,new)) if a=='ok' and b=='fail']|[];[0];[]|保留已有功能的同时修复旧问题|第一项需要独立复现并定位修改|没有新增失败也可能缺少有效复测
可确认为修复的用例|[i for i,(a,b) in enumerate(zip(old,new)) if a=='fail' and b=='ok']|[1];[1];[]|旧失败项现已实际通过|一项修复不能抵消另一项回归|跳过不会构成修复证据
实际执行的比例|round(sum(s!='skip' for s in new)/len(new),3)|1.;1.;.667|完整执行后可以比较所有旧结果|执行完整和结果通过是两个条件|总体覆盖降到三分之二
""","old = ['ok','fail','ok']"),
    *one("changed = {'parser.py','README.md'}\nverified = {'parser.py','tests/test_parse.py'}", """
列出缺少直接核对的改动|对照检查清单找出未覆盖路径，补查说明文档里的行为示例|sorted(changed-verified)|['README.md']
列出额外受影响的路径|一个文件没有直接变更，仍可能因为依赖关系需要重跑测试|sorted(verified-changed)|['tests/test_parse.py']
"""),
)

NOV = (
    *compare("实验占优|总体持平|实验退步","wins,losses,ties", """
6,2,2|同一批十个问题分别回放两个候选版本
3,3,4|十题中有四题无法分出明确优势
2,5,3|对照版本更常达到预期
""", """
排除平局的胜率|round(wins/(wins+losses),3)|.75;.5;.286|只在有明确偏好的样本上比较|胜负对称时条件比例恰好一半|应同时披露有效对照样本数
按平局折半的得分|(wins+ties*.5)/10|.7;.5;.35|保留所有样本后分数低于条件胜率|完整样本与条件样本在此例恰好一致|部分平局会把分数拉向中间
净胜样本数|wins-losses|4;0;-3|解释为胜出数减落败数，保留样本尺度|净值为零不足以说明逐例结果相同|负数提示需要进一步抽查退步样本
有效偏好覆盖|(wins+losses)/10|.8;.6;.7|两条平局不进入方向性判断|只有六题提供明确偏好|单报胜率会遗漏三条平局
"""),
    *one("cases = [('x',1),('x',2),('y',3),('y',4)]", """
按任务族隔离调优与验收|同源变体作为一个整体划分，避免提示优化提前看到验收题的相似实例|[i for group,i in cases if group=='y']|[3,4]
"""),
)

DEC = (
    *compare("低延迟动作|慢工具动作|超时动作","elapsed", """
2|一条十秒总预算的工作流已消耗两秒
7|同一工具调用占用了七秒
12|上游没有在预算内完成，观测到十二秒耗时
""", """
剩余总时限|max(0,10-elapsed)|8;3;0|后续阶段共享这八秒余量|留给汇总与下一步的空间有限|负余量不能继续当成可用时长
为最终回答预留两秒|min(4,max(0,8-elapsed))|4;1;0|单个工具仍受四秒上限保护|缩短子调用的最大等待时间|超时状态下不得启动新调用
当前是否可以再试|10-elapsed>=5|True;False;False|一次预计三秒的重试加上输出预留仍可行|不能耗尽全部剩余时间重试|应返回可核实的部分进展
"""),
    *one("success = [.98,.95,.90]\nfrom math import prod", """
顺序任务的联合成功率|假设各步独立且全部必需，链路成功概率是逐项乘积|round(prod(success),4)|.8379
找出最不稳定的动作|选取成功概率最低的一项作为进一步排查对象，不能假定它一定最好优化|success.index(min(success))|2
估算只重试末步的收益|假定第二次尝试与第一次独立，保留前两步已完成的结果|round(prod(success[:-1])*(1-(1-success[-1])**2),5)|.92169
验证共同故障时的上限|若每一步都依赖同一外部服务，整条链路不可能比最弱必要步骤更可靠|min(success)|.9
判断预算目标|用未重试的联合概率检查九成成功目标，单个步骤都达到目标仍可能整体不足|prod(success)>=.9|False
分解首个失败位置|按前缀已成功的条件计算每一步首次失败的概率，仍采用独立假设|[round(prod(success[:i])*(1-p),4) for i,p in enumerate(success)]|[.02,.049,.0931]
期望执行步数|一旦失败就终止时，第 i 步能否启动只取决于之前是否全部成功|round(sum(prod(success[:i]) for i in range(3)),3)|2.911
"""),
)
MONTHS = [JAN,FEB,MAR,APR,MAY,JUN,JUL,AUG,SEP,OCT,NOV,DEC]
