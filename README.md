# 基于 Python 的考研院校信息爬取与可视化分析系统

## 一、项目简介
本系统从中国研究生招生信息网（研招网）院校库采集全国研究生招生单位基础信息，
经清洗、分级后存入 MySQL，后续基于 Flask 搭建 Web 查询平台，并用 pyecharts
对院校层次、地区分布、分数线趋势等进行可视化分析，辅助考研学生筛选目标院校。

## 二、技术栈
- 开发语言：Python 3.13
- Web 框架：Flask + Flask-SQLAlchemy（ORM）
- 数据库：MySQL 8.0（驱动 PyMySQL）
- 爬虫：requests + BeautifulSoup4（lxml 解析）
- 数据处理：pandas
- 可视化：pyecharts
- 前端：HTML + Jinja2 模板 + 手写 CSS（不依赖 Bootstrap 和外部 CDN）

## 三、目录结构
```
考研project/
├── app.py                  # Flask 主程序入口
├── config.py               # 数据库连接配置
├── models.py               # 4 张数据表模型（University/Major/ScoreLine/Favorite）
├── crawler/
│   ├── school_spider.py    # 院校信息爬虫：翻页抓取、解析、保存 CSV
│   ├── import_to_db.py    # CSV 清洗分级、增量去重后写入 university 表
│   ├── major_spider.py    # 专业目录爬虫：重点专业×重点院校，三层接口抓取
│   ├── major_spider_focus.py  # 定向补抓：按学校名精确查，一校一专业 1 个请求
│   ├── import_major_to_db.py  # 专业数据清洗、关联院校后写入 major 表
│   ├── score_line_spider.py   # 国家线爬虫：2024-2026 网页表格 + 2022-2023 官方 PDF
│   └── import_score_line_to_db.py  # 分数线增量去重后写入 score_line 表
├── utils/
│   ├── school_lists.py     # 985/211 名单与院校层次分级工具
│   └── charts.py           # pyecharts 图表生成：6 个图表函数 + 注册表
├── data/
│   ├── schools.csv         # 院校原始采集数据（936 所）
│   ├── majors.csv          # 招生专业目录采集数据（3319 条 / 112 所院校）
│   ├── score_lines.csv     # 历年国家线数据（158 条）
│   └── fsx2022.pdf / fsx2023.pdf  # 教育部官方分数线 PDF 原始件
├── templates/              # Jinja2 页面模板
│   ├── base.html           # 公共布局：导航栏 + 页脚
│   ├── index.html          # 首页数据概览
│   ├── schools.html        # 院校库检索（筛选 + 分页）
│   ├── school_detail.html  # 院校详情与招生专业目录
│   ├── scorelines.html     # 历年国家线查询与趋势对比
│   ├── visualize.html      # 可视化主页（6 张图表）
│   ├── chart_frame.html    # 单图页面骨架，供 iframe 嵌入
│   └── favorites.html      # 我的收藏列表（按用户隔离）
└── static/
    ├── css/style.css       # 全站样式（不依赖外部 CDN）
    └── js/
        ├── echarts.min.js  # 本地 echarts 引擎（离线可用）
        └── maps/china.js   # 本地中国地图数据（离线可用）
```

## 四、数据库表
| 表名 | 说明 | 当前数据量 |
|------|------|-----------|
| university | 院校基础信息 | 936 所 |
| major | 招生专业目录 | 3319 条 / 覆盖 112 所院校 |
| score_line | 历年国家线（2022-2026） | 158 条 |
| favorite | 个人收藏 | 按用户名隔离 |

### university 表字段
school_code(院校编号/唯一)、school_name(校名)、province(省份)、city(城市)、
school_type(层次:985/211/双一流/普通)、department(主管部门)、is_34(是否34所自划线)

### major 表字段
university_id(外键→university.id)、college(学院)、major_code(专业代码)、
major_name(专业名称)、research_direction(研究方向)、exam_subjects(考试科目,JSON)、
plan_count(招生人数)

### score_line 表字段
year(年份)、category(学科门类)、zone(考生地区:A/B)、total_score(总分线)、
politics(政治单科线)、english(英语单科线)、math_or_pro1(数学/专业课单科线)、
pro2(专业课二,国家线不分,留空)、source(数据来源,国家线)、university_id(院校自划线时关联,国家线为空)

### 当前数据分布
- 院校：985 共 39 所，211 共 72 所，双一流（非985/211）37 所，普通 788 所；自划线 34 所，覆盖 31 省份
- 专业目录：共 3319 条，涉及 112 所院校（985 全部 39 所 + 211 中的 68 所 + 双一流 5 所）
  - 19 类重点专业（计算机科学与技术、软件工程、电子信息、人工智能、机械工程、电气工程、
    信息与通信工程、控制科学与工程、网络空间安全、电子科学与技术、应用统计、金融、工商管理等）
  - 211 中北京中医药大学、中央音乐学院、海军军医大学、空军军医大学 4 所无数据：这些院校本就不招上述工科/财经类专业，属客观情况而非抓取失败
  - 普通院校 788 所不采集（每所按 19 个专业扫一遍请求量不现实），详情页提供研招网官方目录入口
- 国家线：2022-2026 共 5 年、158 条，14 个学科门类主行 + 教育学（体育学）+ 工学（照顾专业），各含 A/B 两区
  - 2024-2026 每年 16 类×2 区 = 32 条；2023 同 32 条；2022 为 30 条（当年官方表未单列交叉学科）
  - 工学 A 区总分线：2022/2023/2024 = 273，2025 = 260，2026 = 264

## 五、运行步骤
1. 确保 MySQL 服务已启动，并在 config.py 中填写正确的 root 密码
2. 采集院校数据（首次或需要更新时运行）：
   ```
   python crawler/school_spider.py
   ```
3. 将 CSV 增量导入数据库（重复运行不会重复插入）：
   ```
   python crawler/import_to_db.py
   ```
4. 采集招生专业目录（重点专业×重点院校，研招网专业目录三层接口）：
   ```
   python crawler/major_spider.py
   ```
5. 将专业数据导入 major 表（关联院校、增量去重）：
   ```
   python crawler/import_major_to_db.py
   ```
6. 采集历年国家线（2024-2026 网页 + 2022-2023 官方 PDF）：
   ```
   python crawler/score_line_spider.py
   ```
   缺少的 PDF 会自动下载到 data/ 目录。
7. 将国家线导入 score_line 表（增量去重）：
   ```
   python crawler/import_score_line_to_db.py
   ```
8. 启动 Web 服务：
   ```
   python app.py
   ```
   浏览器访问 http://127.0.0.1:5000

## 六、国家线采集说明
- 数据来源（均为教育部/研招网公开页面）：
  - 2024/2025/2026：研招网 kp 栏目国家线公告页，单张 `<table class="table01">`，
    用 rowspan/colspan 组织，需先展开成二维矩阵再按列取值
  - 2022/2023：教育部、中国政府网发布的官方 PDF，用 pdfplumber 的 `extract_tables()` 解析
- 各年表格结构差异（解析时必须按年区分）：
  - 2025/2026：数据从第 3 行开始，数字列起于索引 2，含"少数民族总分"列
  - 2024：因 colspan 造成重复列，数字列右移一位起于索引 3，无少数民族总分列，末尾有政策说明行需过滤
  - 2022/2023 PDF：跳过 2 行表头，数字列起于索引 1，门类命名不同
    （如"教育学(不含体育学)""工学(不含工学照顾专业)""医学(不含中医类照顾专业)"）
- 门类名归一化：统一为 14 个主门类 + "教育学（体育学）" + "工学（照顾专业）"，
  使五年数据可纵向对比；管理学各专硕（工商管理/公共管理/会计等）单独划线，
  因 2022/2023 官方表未细分，为保持口径一致未采集

## 七、专业目录采集说明
- 数据来源：研招网硕士专业目录，三层 AJAX 接口：
  1. `POST /zsml/rs/zys.do` —— 查专业列表（学术学位用门类代码 mldm，专业学位用领域代码 yjxkdm）
  2. `POST /zsml/rs/zydws.do` —— 某专业的招生单位列表（含 schId/dwdm/sign）
  3. `POST /zsml/rs/yjfxs.do` —— 某单位某专业的研究方向/考试科目/招生人数
- 采集范围：用户确认的重点专业清单 × 985/211/双一流重点院校（共 148 所，从 university 表筛出）
- 注意事项：
  - `yjfxs.do` 需在请求头 Referer 携带 `zydetail.do?zydm=...`，否则接口判定未登录
  - 该接口未登录有 IP 总量配额，用尽后返回"请登录"且恢复较慢，故脚本采用"遇风控跳过"策略
- 考试科目以 JSON 数组存入 exam_subjects 字段（如 101 思想政治理论、201 英语（一）、408 计算机学科专业基础）

### 采集策略修订：从“按专业扫全国”改为“按院校定向”

第一版爬虫按“专业 → 全国招生单位”的方向扫，问题出在 `zydws.do` 的返回：

- 一个专业有 274 所招生单位，接口每页只返回 **10 条**，原代码只取了第 1 页就结束，没有翻页；
- 这 10 条恰好按院校代码升序排列，全是北京院校（10001 起）；
- 结果 936 所院校里只有 31 所有数据、且集中在北京，连四川大学、重庆大学这些目标院校一条都没有。

修正分两步：

1. **补翻页**：`zydws.do` 与 `yjfxs.do` 一样带 `nextPageAvailable` 和 `startOfNextPage`，翻页逻辑必须写全，否则数据只取到第一页。
2. **改用学校名精确过滤**：`zydws.do` 支持 `dwmc` 参数，传“四川大学”直接返回该校这一条，一校一专业只花 1 个请求。请求量从 19×28=532 降到 19×N（N 为院校数），配额才撑得住。

新增脚本 `crawler/major_spider_focus.py`：

```bash
python crawler/major_spider_focus.py                      # 默认 5 所目标院校
python crawler/major_spider_focus.py 四川大学 重庆大学      # 指定院校
python data/_batch_type.py 211                            # 按层次批量补齐缺口院校
```

抓完仍是 `save()` 追加去重写 `data/majors.csv`，再跑 `crawler/import_major_to_db.py` 增量入库；脚本可反复重跑，缺的院校会被自动识别（按“major 表里有没有记录”判定）。

覆盖口径要如实写进页面：院校基础信息 936 所全覆盖，招生专业目录只覆盖 985/211 等重点院校，普通院校不采集（788 所，请求量不现实），详情页给出研招网官方目录入口。

## 八、Web 页面功能

| 页面 | 路由 | 说明 |
|------|------|------|
| 数据概览 | `/` | 院校/专业/分数线规模统计、院校层次分布条形图、功能入口 |
| 院校库检索 | `/schools` | 按校名关键词、省份、层次（985/211/双一流/普通）、自划线资格组合筛选，分页每页 20 条 |
| 院校详情 | `/school/<id>` | 院校基础信息 + 招生专业目录（学院、研究方向、考试科目、招生人数） |
| 历年国家线 | `/scorelines` | 按年份、学科门类、A/B 区查询；选中门类时额外输出五年总分线趋势对比 |

技术实现要点：
- 模板用 Jinja2 继承（`base.html` 定义导航与页脚，各页面只填 `content` 块）
- 分页用 Flask-SQLAlchemy 的 `paginate()`，翻页链接保留全部筛选条件
- `exam_subjects` 以 JSON 字符串存储，通过自定义 Jinja2 过滤器 `subjects` 解析成标签列表渲染
- 样式为自写 CSS（`static/css/style.css`），不依赖外部 CDN，断网也能正常显示
- 院校层次徽章按 985 / 211 / 双一流 / 普通四类着色，A/B 区分别用蓝、紫标签区分

## 九、数据可视化（pyecharts）

访问 `/visualize` 可看到 6 张交互式图表（鼠标悬停显示数值），每张图表同时有独立的 `/chart/<key>` 页面，便于单独嵌入或截图。

| 图表 | key | 类型 | 数据口径 |
|------|-----|------|----------|
| 全国院校分布地图 | `province_map` | Map | university 表按 province 分组计数，覆盖 31 个省级行政区 |
| 院校层次结构 | `type_pie` | 环形 Pie | university 表按 school_type 分组，共 936 所 |
| 重点院校省份分布 | `key_province_bar` | 横向 Bar | 仅 985/211/双一流（148 所），取数量前 12 的省市 |
| 工学国家线五年趋势 | `gongxue_line` | 双 Y 轴 Line | score_line 表 category='工学'、zone='A'，2022–2026 |
| 各门类总分线对比 | `category_bar` | 纵向 Bar | 2026 年 A 区各门类总分线，降序 |
| 招生记录最多的专业 | `major_bar` | 横向 Bar | major 表按 major_name 计数，取 Top 10 |

技术实现要点：

- 图表生成集中在 `utils/charts.py`，用 `CHART_REGISTRY` 字典把 key 映射到函数，`build_chart(key)` 统一取用；`app.py` 的 `/chart/<key>` 路由查不到 key 时返回 404。这样加一张图只需写一个函数并注册一行。
- **离线可用**：`CurrentConfig.ONLINE_HOST = "/static/js/"`，把 echarts.min.js（1.1 MB）和 china.js（91 KB）下载到本地，页面不引用任何外部 CDN，断网也能渲染。
- **地图坑（已修）**：echarts 的 china 地图区域名是法定全称（"北京市""内蒙古自治区"），而院校库存的是简称（"北京""内蒙古"）。名字对不上时地图能画出轮廓但整片灰白、数据不着色。解决方式是加一张 `PROVINCE_TO_MAP` 简称→全称映射表，出图前先转换；`MAP_TO_PROVINCE` 保留反向映射备用。
- **双 Y 轴坑（已修）**：`Chart.set_global_opts()` 不接受 `grid_opts` 参数（会抛 TypeError），布局只能靠 title/legend 的 `pos_*` 和坐标轴的 `name_location`、`name_gap` 调；图例放右上、标题放左上、轴名放中部，才能避免标题、图例、轴名三者互相压字。
- 单图页面用 `render_embed()` 生成完整 HTML，再由 `chart_frame.html` 通过 `{{ chart_html|safe }}` 输出，主页面用 iframe 嵌入，各图互不干扰。

## 十、个人收藏功能

第 7 周在既有的检索与可视化之上，补上了"挑院校"这一步的闭环：看到合适的学校先存下来。

**功能**

| 位置 | 行为 |
|------|------|
| 导航栏右侧 | 未登录时显示用户名输入框；填入后按 session 记住，显示 `👤 用户名` 与"退出" |
| 院校详情页 | 右上角「☆ 收藏该院校」/「★ 已收藏」，点击即在收藏与取消之间切换 |
| 院校库列表 | 已收藏的院校名前面带橙色 ★，翻页时也能看到 |
| 我的收藏 `/favorites` | 按收藏时间倒序列出院校，带层次徽章、省份、主管部门、专业目录条数、收藏时间；可一键取消或进详情 |

**四个路由**

- `POST /login` — 收一个 `user_name` 写进 `session`，重定向回来源页
- `GET /logout` — 清 session，重定向回来源页
- `POST /favorite/<uid>` — 收藏/取消收藏**同一个地址**，用"查得到就删、查不到就加"实现切换
- `GET /favorites` — 当前用户的收藏列表

**设计取舍（这块是答辩可以讲的点）**

- **为什么不做密码体系**：本项目的主线是数据采集与可视化，账号只是为了"收藏能区分人"。完整注册登录要引入密码哈希、防暴力破解、找回密码等一整套，属于另一个题目。因此做成"填个名字就进"的轻量会话，功能上够用，也避免把安全做得半生不熟反而出问题。代价是任何人填同一个名字就能看到那批收藏——这一点已在 README 里明确写出，不藏着。
- **为什么用 POST 而不是 GET 切换收藏**：GET 应保持幂等，刷新页面不该改变数据。收藏是有副作用的写操作，必须用 POST 提交表单；同时也不依赖 JavaScript，关掉 JS 整个流程照样能用。
- **防重复收藏**：`favorite` 表没有加数据库唯一约束（建表时就没设），所以在业务层做判断——收藏前先按 `(user_name, university_id)` 查一次，存在就跳过。这样同一所院校对同一用户永远只有一条记录，且不会因为并发插入把页面搞出重复项。
- **`is_fav` 用一次查询算出来，不在模板里查库**：详情页的路由先查出 `is_fav` 再传模板；院校列表页则是把当前页 20 个 `id` 一次性 `IN` 查询拿到 `fav_ids` 集合，避免模板里循环打数据库（N+1 查询）。

**踩到的一个坑：导航栏被挤爆**

加了第 5 个导航项和右侧用户区之后，窄窗口（655px）下 `flex` 容器不允许换行，浏览器只能把每个元素压窄，结果品牌名折成两行、五个菜单各折两行、用户名和"退出"也各断成两截。

修法是给 `.brand` / `.nav-links a` / `.user-box` 都加 `white-space: nowrap` 和 `flex: 0 0 auto`（禁止收缩），再让 `.navbar .container` 允许 `flex-wrap: wrap`，并用 `.user-box { margin-left: auto }` 保证它换到第二行时仍然靠右。现在窄屏是"品牌+5 个菜单一行、用户名一行靠右"，不会再有半截字。

## 十一、已知说明与后续计划
- city（城市）字段：研招网列表页未提供，当前预留为空，后续可从院校详情页补充。
- 985/211 层次依据官方名单匹配判定；"双一流"标签取自研招网页面标注。
- major 表个别院校因研招网登录风控未能抓取（数据主体完整，足够支撑可视化）。
- 2022 年官方学术学位表未单列"交叉学科"，故该年比其余年份少 2 条（A/B 区各一），属客观情况。
- **school_code 字段存的是研招网内部院校编号（如北京大学 367878），不是教育部标准院校代码（10001）**。页面上的"院校代码"列目前显示的就是这个内部编号，后续若要改成标准代码，需要另找一份对照表或在院校详情页补采。
- 已完成：环境搭建 → 院校库 → 专业目录 → 国家线 → Flask 多条件检索页面 → pyecharts 可视化 → 个人收藏功能。
- 后续阶段：工程收尾（requirements.txt / .gitignore / 密码外置）→ 项目报告与数据分析章节。
