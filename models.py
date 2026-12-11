# models.py - 数据库表结构定义（对应4张表）

from flask_sqlalchemy import SQLAlchemy
from datetime import datetime

# 创建数据库操作对象
db = SQLAlchemy()


# ========== 表1：院校表 ==========
class University(db.Model):
    __tablename__ = 'university'  # 数据库表名

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)   # 主键，自增
    school_code = db.Column(db.String(20), unique=True, comment='院校代码')  # 院校代码，唯一
    school_name = db.Column(db.String(100), nullable=False, comment='院校名称')
    province = db.Column(db.String(50), comment='所在省份')
    city = db.Column(db.String(50), comment='所在城市')
    school_type = db.Column(db.String(50), comment='院校层次:985/211/双一流/普通')
    department = db.Column(db.String(100), comment='主管部门')
    is_34 = db.Column(db.String(10), default='否', comment='是否34所自划线:是/否')

    # 一个学校有多个专业（关联关系）
    majors = db.relationship('Major', backref='university', lazy=True)

    def __repr__(self):
        return f'<University {self.school_name}>'


# ========== 表2：专业表 ==========
class Major(db.Model):
    __tablename__ = 'major'

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    university_id = db.Column(db.Integer, db.ForeignKey('university.id'), comment='所属院校ID')
    college = db.Column(db.String(100), comment='学院')
    major_code = db.Column(db.String(20), comment='专业代码')
    major_name = db.Column(db.String(100), comment='专业名称')
    research_direction = db.Column(db.String(200), comment='研究方向')
    exam_subjects = db.Column(db.Text, comment='考试科目(JSON格式)')
    plan_count = db.Column(db.Integer, comment='招生人数')

    def __repr__(self):
        return f'<Major {self.major_name}>'


# ========== 表3：分数线表 ==========
class ScoreLine(db.Model):
    __tablename__ = 'score_line'

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    year = db.Column(db.Integer, nullable=False, comment='年份')
    category = db.Column(db.String(50), comment='学科门类:工学/理学/经济学...')
    zone = db.Column(db.String(10), comment='A区/B区')
    total_score = db.Column(db.Integer, comment='总分线')
    politics = db.Column(db.Integer, comment='政治单科线')
    english = db.Column(db.Integer, comment='英语单科线')
    math_or_pro1 = db.Column(db.Integer, comment='数学/专业课一线')
    pro2 = db.Column(db.Integer, comment='专业课二线')
    source = db.Column(db.String(20), comment='数据来源:国家线/院校自划线')
    university_id = db.Column(db.Integer, db.ForeignKey('university.id'), nullable=True, comment='院校ID(院校线才有)')

    def __repr__(self):
        return f'<ScoreLine {self.year}-{self.category}>'


# ========== 表4：收藏表 ==========
class Favorite(db.Model):
    __tablename__ = 'favorite'

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    user_name = db.Column(db.String(50), default='user', comment='用户名')
    university_id = db.Column(db.Integer, db.ForeignKey('university.id'), comment='收藏的院校ID')
    create_time = db.Column(db.DateTime, default=datetime.now, comment='收藏时间')

    # 关联院校表，方便查收藏的院校信息
    university = db.relationship('University', backref='favorites')

    def __repr__(self):
        return f'<Favorite {self.user_name}-{self.university_id}>'
