# data/_test_fav.py - 第7周收藏功能回归测试
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import app
from models import db, Favorite, University

TEST_USER = '_pytest_收藏测试'
SCU_ID = 770  # 四川大学

ok, fail = 0, 0


def check(name, cond, extra=''):
    global ok, fail
    if cond:
        ok += 1
        print(f'  [OK]   {name}')
    else:
        fail += 1
        print(f'  [FAIL] {name}  {extra}')


with app.app_context():
    # 清掉历史测试数据
    Favorite.query.filter_by(user_name=TEST_USER).delete()
    db.session.commit()
    before = Favorite.query.count()

    c = app.test_client()

    print('--- 1. 未登录状态 ---')
    r = c.get('/favorites')
    check('未登录访问 /favorites 返回 200', r.status_code == 200, r.status_code)
    check('未登录显示进入提示', '还没有进入系统' in r.get_data(as_text=True))

    r = c.get(f'/school/{SCU_ID}')
    body = r.get_data(as_text=True)
    check('未登录详情页不显示收藏按钮', '收藏该院校' not in body)
    check('未登录详情页给出提示', '在右上角填个用户名' in body)

    print('--- 2. 登录 ---')
    r = c.post('/login', data={'user_name': TEST_USER},
               follow_redirects=False)
    check('POST /login 重定向', r.status_code == 302, r.status_code)
    r = c.get('/')
    check('导航栏显示用户名', TEST_USER in r.get_data(as_text=True))

    print('--- 3. 空收藏列表 ---')
    r = c.get('/favorites')
    check('登录后 /favorites 200', r.status_code == 200)
    check('显示空状态', '还没有收藏任何院校' in r.get_data(as_text=True))

    print('--- 4. 收藏四川大学 ---')
    r = c.get(f'/school/{SCU_ID}')
    check('详情页出现收藏按钮', '☆ 收藏该院校' in r.get_data(as_text=True))

    r = c.post(f'/favorite/{SCU_ID}', data={'next': f'/school/{SCU_ID}'})
    check('收藏后重定向', r.status_code == 302, r.status_code)

    with app.app_context():
        n = Favorite.query.filter_by(user_name=TEST_USER).count()
    check('数据库新增 1 条收藏', n == 1, n)

    r = c.get(f'/school/{SCU_ID}')
    check('按钮切换为已收藏', '★ 已收藏' in r.get_data(as_text=True))

    r = c.get('/favorites')
    body = r.get_data(as_text=True)
    check('收藏列表出现四川大学', '四川大学' in body)
    check('列表显示专业目录条数', '专业目录 59 条' in body, '实际渲染有偏差')
    check('列表显示收藏时间', '收藏于' in body)

    print('--- 5. 院校库标星 ---')
    r = c.get('/schools?keyword=四川大学')
    check('院校库有收藏星标', 'fav-star' in r.get_data(as_text=True))

    print('--- 6. 取消收藏 ---')
    r = c.post(f'/favorite/{SCU_ID}', data={'next': '/favorites'})
    check('取消后重定向', r.status_code == 302, r.status_code)
    with app.app_context():
        n = Favorite.query.filter_by(user_name=TEST_USER).count()
    check('数据库收藏清零', n == 0, n)

    r = c.get('/favorites')
    check('列表回到空状态', '还没有收藏任何院校' in r.get_data(as_text=True))

    print('--- 7. 重复收藏不产生重复记录 ---')
    c.post(f'/favorite/{SCU_ID}', data={})
    c.post(f'/favorite/{SCU_ID}', data={})   # 第二次是取消
    c.post(f'/favorite/{SCU_ID}', data={})   # 第三次重新收藏
    with app.app_context():
        n = Favorite.query.filter_by(user_name=TEST_USER,
                                     university_id=SCU_ID).count()
    check('同校同用户只有 1 条', n == 1, n)

    print('--- 8. 退出登录 ---')
    r = c.get('/logout', follow_redirects=True)
    check('退出后回到首页', r.status_code == 200, r.status_code)
    r = c.get('/favorites')
    body = r.get_data(as_text=True)
    check('退出后 /favorites 回到未登录态', '还没有进入系统' in body)
    check('退出后导航栏回到登录框', '填个用户名进入' in body)

    print('--- 9. 收藏不存在的院校 ---')
    r = c.post('/login', data={'user_name': TEST_USER})
    r = c.post('/favorite/999999', data={})
    check('收藏不存在院校返回 404', r.status_code == 404, r.status_code)

    print('--- 10. 清理测试数据 ---')
    with app.app_context():
        Favorite.query.filter_by(user_name=TEST_USER).delete()
        db.session.commit()
        after = Favorite.query.count()
    check(f'测试数据已清理（{before} -> {after}）', after == before)

print(f'\nfailed cases: {fail}   passed: {ok}')
sys.exit(1 if fail else 0)