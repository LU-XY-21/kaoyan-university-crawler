# app.py - Flask 主程序入口

import json
import requests as http

from flask import (Flask, abort, flash, render_template, redirect,
                   request, session, url_for)
from sqlalchemy import text

from config import (DB_USER, DB_PASSWORD, DB_HOST, DB_PORT, DB_NAME,
                    AI_ENABLED, AI_SERVICE_URL)
from models import db, University, Major, ScoreLine, Favorite
from utils.charts import CHART_REGISTRY, build_chart
from ai import ratelimit
from ai.rag import answer_question

# 创建 Flask 应用
app = Flask(__name__)

# session 加密密钥（收藏功能用 session 记住当前用户名）
app.secret_key = 'kaoyan-project-session-key-2026'

# 数据库连接地址（把各项配置拼起来）
app.config['SQLALCHEMY_DATABASE_URI'] = (
    f'mysql+pymysql://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}?charset=utf8mb4'
)
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

# 把数据库和 Flask 应用绑定
db.init_app(app)


# ========== 用户会话（最简“登录”：只记用户名，不做密码体系） ==========
def current_user():
    """从 session 读当前用户名；没登录返回 None。"""
    name = (session.get('user_name') or '').strip()
    return name or None


@app.context_processor
def inject_user():
    """把当前用户名注入全部模板，导航栏、收藏按钮直接可用。"""
    return {'current_user': current_user()}


def parse_subjects(raw):
    """把 exam_subjects 字段（JSON 字符串）转成列表，供模板遍历。"""
    if not raw:
        return []
    try:
        data = json.loads(raw)
    except (json.JSONDecodeError, TypeError):
        return [str(raw)]
    return [str(x) for x in data] if isinstance(data, list) else [str(data)]


app.jinja_env.filters['subjects'] = parse_subjects


# ========== 路由：首页数据概览 ==========
@app.route('/')
def index():
    stats = {
        'universities': University.query.count(),
        'provinces': db.session.execute(
            text('SELECT COUNT(DISTINCT province) FROM university WHERE province IS NOT NULL')
        ).scalar() or 0,
        'majors': Major.query.count(),
        'major_schools': db.session.execute(
            text('SELECT COUNT(DISTINCT university_id) FROM major')
        ).scalar() or 0,
        'scores': ScoreLine.query.count(),
        'score_years': db.session.execute(
            text('SELECT COUNT(DISTINCT year) FROM score_line')).scalar() or 0,
        'score_categories': db.session.execute(
            text('SELECT COUNT(DISTINCT category) FROM score_line')).scalar() or 0,
        'is34': University.query.filter_by(is_34='是').count(),
    }

    # 院校层次分布
    type_rows = db.session.execute(
        text('SELECT school_type, COUNT(*) FROM university GROUP BY school_type')
    ).all()
    type_map = {r[0]: r[1] for r in type_rows}
    total = sum(type_map.values()) or 1
    type_dist = []
    for label, cls in [('985 院校', 't985'), ('211 院校', 't211'),
                       ('双一流（非 985/211）', 'tsyl'), ('普通院校', 'tpt')]:
        key = {'985 院校': '985', '211 院校': '211',
               '双一流（非 985/211）': '双一流', '普通院校': '普通'}[label]
        count = type_map.get(key, 0)
        type_dist.append({
            'label': label, 'cls': cls, 'count': count,
            'percent': round(count / total * 100, 1),
        })

    return render_template('index.html', stats=stats, type_dist=type_dist,
                           active_nav='index')


# ========== 路由：院校库检索 ==========
@app.route('/schools')
def schools():
    keyword = request.args.get('keyword', '').strip()
    province = request.args.get('province', '').strip()
    school_type = request.args.get('school_type', '').strip()
    is_34 = request.args.get('is_34', '').strip()
    page = request.args.get('page', 1, type=int)

    query = University.query
    if keyword:
        query = query.filter(University.school_name.like(f'%{keyword}%'))
    if province:
        query = query.filter(University.province == province)
    if school_type:
        query = query.filter(University.school_type == school_type)
    if is_34:
        query = query.filter(University.is_34 == is_34)

    pagination = query.order_by(University.id).paginate(
        page=page, per_page=20, error_out=False)

    provinces = [r[0] for r in db.session.execute(
        text('SELECT DISTINCT province FROM university '
             'WHERE province IS NOT NULL ORDER BY province'))]

    # 专业目录覆盖院校数（口径：major 表里有记录的院校）
    major_covered = db.session.execute(
        text('SELECT COUNT(DISTINCT university_id) FROM major')).scalar() or 0

    # 当前页里哪些院校已被当前用户收藏（列表上标星）
    fav_ids = set()
    user = current_user()
    if user:
        ids = [u.id for u in pagination.items]
        if ids:
            fav_ids = {r[0] for r in db.session.query(Favorite.university_id)
                       .filter(Favorite.user_name == user,
                               Favorite.university_id.in_(ids)).all()}

    return render_template('schools.html', pagination=pagination,
                           provinces=provinces, keyword=keyword,
                           province=province, school_type=school_type,
                           is_34=is_34, major_covered=major_covered,
                           fav_ids=fav_ids,
                           active_nav='schools')


# ========== 路由：院校详情 ==========
@app.route('/school/<int:uid>')
def school_detail(uid):
    school = University.query.get_or_404(uid)
    majors = Major.query.filter_by(university_id=uid) \
        .order_by(Major.major_code, Major.college).all()

    user = current_user()
    is_fav = bool(user) and Favorite.query.filter_by(
        user_name=user, university_id=uid).first() is not None

    return render_template('school_detail.html', school=school,
                           majors=majors, is_fav=is_fav,
                           active_nav='schools')


# ========== 路由：历年分数线 ==========
@app.route('/scorelines')
def scorelines():
    years = [r[0] for r in db.session.execute(
        text('SELECT DISTINCT year FROM score_line ORDER BY year DESC'))]
    categories = [r[0] for r in db.session.execute(
        text('SELECT DISTINCT category FROM score_line ORDER BY category'))]

    year = request.args.get('year', type=int) or (years[0] if years else 2026)
    category = request.args.get('category', '').strip()
    zone = request.args.get('zone', '').strip()

    query = ScoreLine.query.filter_by(year=year)
    if category:
        query = query.filter(ScoreLine.category == category)
    if zone:
        query = query.filter(ScoreLine.zone == zone)
    rows = query.order_by(ScoreLine.category, ScoreLine.zone).all()

    # 指定门类时，额外给出五年趋势（默认看 A 区）
    trend = []
    trend_zone = zone or 'A'
    if category:
        trend = ScoreLine.query.filter_by(category=category, zone=trend_zone) \
            .order_by(ScoreLine.year).all()

    return render_template('scorelines.html', rows=rows, years=years,
                           categories=categories, year=year, category=category,
                           zone=zone, trend=trend, trend_zone=trend_zone,
                           trend_category=category,
                           source=rows[0].source if rows else '国家线',
                           active_nav='scorelines')


# ========== 路由：数据可视化页面 ==========
@app.route('/visualize')
def visualize():
    return render_template('visualize.html', active_nav='visualize')


# ========== 路由：单个图表的渲染页（供 iframe 嵌入） ==========
@app.route('/chart/<key>')
def chart(key):
    chart_obj = build_chart(key)
    if chart_obj is None:
        abort(404)
    return render_template('chart_frame.html',
                           chart_html=chart_obj.render_embed())


# ========== 路由：最简登录（只填用户名，存进 session） ==========
@app.route('/login', methods=['POST'])
def login():
    name = (request.form.get('user_name') or '').strip()[:50]
    if name:
        session['user_name'] = name
        flash(f'已进入：{name}。现在可以收藏院校了。', 'ok')
    else:
        flash('用户名不能为空。', 'warn')
    back = request.form.get('next') or url_for('index')
    return redirect(back)


@app.route('/logout')
def logout():
    session.pop('user_name', None)
    flash('已退出当前用户。已收藏的记录仍保存在数据库里，重新用同名进入即可看到。', 'ok')
    return redirect(request.referrer or url_for('index'))


# ========== 路由：收藏 / 取消收藏（同一个地址切换状态） ==========
@app.route('/favorite/<int:uid>', methods=['POST'])
def favorite_toggle(uid):
    user = current_user()
    if not user:
        flash('请先在右上角填写用户名，再收藏院校。', 'warn')
        return redirect(url_for('school_detail', uid=uid))

    University.query.get_or_404(uid)
    fav = Favorite.query.filter_by(user_name=user, university_id=uid).first()
    if fav:
        db.session.delete(fav)
        db.session.commit()
        flash('已取消收藏。', 'ok')
    else:
        db.session.add(Favorite(user_name=user, university_id=uid))
        db.session.commit()
        flash('已加入「我的收藏」。', 'ok')

    back = request.form.get('next') or url_for('school_detail', uid=uid)
    return redirect(back)


# ========== 路由：我的收藏列表 ==========
@app.route('/favorites')
def favorites():
    user = current_user()
    rows = []
    if user:
        rows = Favorite.query.filter_by(user_name=user) \
            .order_by(Favorite.create_time.desc()).all()

    # 每所收藏院校带一条专业记录数，方便一眼看出有没有专业目录
    counts = {}
    if rows:
        ids = [r.university_id for r in rows]
        counts = {r[0]: r[1] for r in db.session.query(
            Major.university_id, db.func.count(Major.id)).filter(
            Major.university_id.in_(ids)).group_by(Major.university_id).all()}

    return render_template('favorites.html', favorites=rows,
                           major_counts=counts, active_nav='favorites')


# ========== 路由：AI 智能问答 ==========
AI_EXAMPLES = [
    '我考 380 分，想留在四川读软件工程，有哪些能冲的学校',
    '北京 985 的计算机专业，招生人数最多的是哪几个',
    '上海 211 有没有人工智能方向，考什么科目',
    '工学 2026 年国家线是多少',
]


def ask_ai_service(question, timeout=70):
    """优先走独立的 AI 微服务（FastAPI，8000 端口）。

    服务没起来或超时，返回 None，由调用方在本进程里就地算一遍。
    这样"AI 服务挂了"不会变成"整个页面打不开"。
    """
    try:
        resp = http.post(AI_SERVICE_URL + '/ask',
                         json={'question': question}, timeout=timeout)
        if resp.status_code != 200:
            return None
        return resp.json()
    except (http.RequestException, ValueError):
        return None


@app.route('/ai')
def ai_page():
    question = request.args.get('q', '').strip()
    return render_template('ai.html', question=question, result=None,
                           ai_enabled=AI_ENABLED, examples=AI_EXAMPLES,
                           usage=ratelimit.snapshot(current_user()),
                           active_nav='ai')


@app.route('/ai/ask', methods=['POST'])
def ai_ask():
    # chip 是示例问题按钮（点了直接提交），question 是输入框，chip 优先
    question = (request.form.get('chip')
                or request.form.get('question') or '').strip()
    if not question:
        flash('先写个问题再问吧。', 'warn')
        return redirect(url_for('ai_page'))
    if len(question) > 300:
        question = question[:300]

    user = current_user() or '匿名访客'

    # 只有真正会调大模型时才计数；本地检索模式不消耗额度
    if AI_ENABLED:
        allowed, message = ratelimit.check_and_consume(user)
        if not allowed:
            flash(message, 'warn')
            return render_template('ai.html', question=question, result=None,
                                   ai_enabled=AI_ENABLED, examples=AI_EXAMPLES,
                                   usage=ratelimit.snapshot(user),
                                   active_nav='ai')

    result = ask_ai_service(question)
    if result is None:
        # AI 服务不可用，退回本进程直接算（功能和结果一致，只是没走微服务）
        result = answer_question(question)
        result['via'] = 'in-process'

    if result.get('error'):
        flash('AI 生成暂时不可用（%s），下面显示的是数据库检索结果。'
              % result['error'][:60], 'warn')

    return render_template('ai.html', question=question, result=result,
                           ai_enabled=AI_ENABLED, examples=AI_EXAMPLES,
                           usage=ratelimit.snapshot(user),
                           active_nav='ai')


# ========== 程序入口 ==========
if __name__ == '__main__':
    # 第一次运行：自动创建所有数据表
    with app.app_context():
        db.create_all()
        print('✅ 数据库表创建成功！')

    # 启动网页服务
    app.run(debug=True)
