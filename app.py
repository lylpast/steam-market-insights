import json
import os
import sys
import subprocess
from pathlib import Path
from flask import Flask, render_template, request, redirect, session
from utils.query import QueryData
from utils.get_data import get_table_data, get_search_data, get_analysis_data, get_search_by_type
from itertools import islice
from datetime import timedelta

query = QueryData()

app = Flask(__name__)
app.secret_key = 'abc'


def start_background_spider():

    root_dir = Path(__file__).parent.resolve()
    deal_script = root_dir / 'analyzer' / 'deal_data.py'
    if deal_script.exists():
        print(">>> [系统启动] 正在初始化首轮数据分析...")
        subprocess.run([sys.executable, str(deal_script)])

    possible_spider_paths = [
        root_dir / 'spiders' / '爬取.py',
    ]

    spider_script = next((p for p in possible_spider_paths if p.exists()), None)

    if spider_script:
        print(f">>> [系统启动] 已在后台启动实时爬虫与分析流水线: {spider_script}")
        subprocess.Popen([sys.executable, str(spider_script)])
    else:
        print(">>> [提示] 未自动匹配到爬虫脚本路径，请检查 app.py 中的 possible_spider_paths。")


@app.route('/')
def index():
    return redirect('/login')


@app.route('/home')
def home():
    if 'username' not in session:
        return redirect('/login')
    username = session['username']

    return render_template(
        'index.html',
        username=username,
        max_types=get_analysis_data('max_types'),
        max_prices=get_analysis_data('max_prices'),
        max_discount=get_analysis_data('max_discounts'),
        platforms=get_analysis_data('platforms'),
        Deal_Score=get_analysis_data('Deal_Score'),
        F2P_Score=get_analysis_data('F2P_Score'),
        top_types=get_analysis_data('top_types')
    )


@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        form = dict(request.form)
        sql = "SELECT * FROM user WHERE username = %s"
        args = [form['username']]
        users = query.query_mysql(sql, args, 'select')

        if not users:
            return 'Invalid username or password'

        user_data = users[0]
        db_username = user_data[1]
        db_password = user_data[2]

        if form['password'] == db_password:
            if 'remember' in form:
                session.permanent = True
                app.permanent_session_lifetime = timedelta(days=7)
            else:
                session.permanent = False
            session['username'] = db_username
            return redirect('/home')
        else:
            return 'Invalid username or password'
    else:
        return render_template('pages-login.html')


@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'GET':
        return render_template('pages-register.html')

    if request.method == 'POST':
        form = dict(request.form)

        if not (form['username'] and form['password'] and form['confirm']):
            return 'Username or password is empty'
        if form['password'] != form['confirm']:
            return 'Passwords do not match'

        sql_check = "SELECT * FROM user WHERE username = %s"
        args_check = [form['username']]
        existing_user = query.query_mysql(sql_check, args_check, 'select')

        if existing_user:
            return 'Username already exists'
        else:
            sql_insert = "INSERT INTO user (username, password) VALUES (%s, %s)"
            args_insert = (form['username'], form['password'])
            query.query_mysql(sql_insert, args_insert, 'insert')
            return redirect('/login')

    return "This should not happen", 405


@app.route('/table', methods=['GET', 'POST'])
def table_view():
    if 'username' not in session:
        return redirect('/login')
    username = session['username']
    table_data = get_table_data(query)

    return render_template(
        'table-data.html',
        table_data=table_data,
        username=username
    )


@app.route('/search', methods=['GET', 'POST'])
def search_view():
    if 'username' not in session:
        return redirect('/login')
    username = session['username']

    if request.method == 'POST':
        form = dict(request.form)
        data = get_search_data(query, form['search-input'])
        return render_template(
            'search-games.html',
            username=username,
            data=data
        )
    else:
        data = get_search_data(query, None)
        return render_template(
            'search-games.html',
            username=username,
            data=data
        )


@app.route('/price')
def price_view():
    if 'username' not in session:
        return redirect('/login')
    username = session['username']

    return render_template(
        'price-analysis.html',
        username=username,
        prices=json.dumps(get_analysis_data('prices')),
        avg_review_by_price=json.dumps(get_analysis_data('avg_review_by_price'))
    )


@app.route('/type')
def type_view():
    if 'username' not in session:
        return redirect('/login')
    username = session['username']

    types: dict = get_analysis_data('types')
    if types:
        types_part = dict(islice(types.items(), 20))
    else:
        types_part = {}

    return render_template(
        'type-analysis.html',
        username=username,
        types_part=json.dumps(types_part),
        types=json.dumps(types),
        type_quadrant_data=json.dumps(get_analysis_data('type_quadrant_data'))
    )


@app.route('/review')
def review_view():
    if 'username' not in session:
        return redirect('/login')
    username = session['username']

    return render_template(
        'review-analysis.html',
        username=username,
        reviews=get_analysis_data('reviews'),
        good_vs_bad_analysis=get_analysis_data('good_vs_bad_analysis')
    )


@app.route('/year', methods=['GET', 'POST'])
def year_view():
    if 'username' not in session:
        return redirect('/login')
    username = session['username']

    return render_template(
        'year-analysis.html',
        username=username,
        years=get_analysis_data('years'),
        type_trends_by_year=get_analysis_data('type_trends_by_year')
    )


@app.route('/advanced')
def advanced_view():
    if 'username' not in session:
        return redirect('/login')
    username = session['username']

    return render_template(
        'advanced-analysis.html',
        username=username,
        developer_analysis=json.dumps(get_analysis_data('developer_analysis')),
        optimization_analysis=json.dumps(get_analysis_data('optimization_analysis')),
        nlp_wordcloud=json.dumps(get_analysis_data('nlp_wordcloud')),
        tag_correlation=json.dumps(get_analysis_data('tag_correlation'))
    )


@app.route('/game_search/<string:title>')
def game_search_by_title(title):
    if 'username' not in session:
        return redirect('/login')
    username = session['username']
    data = get_search_data(query, title)
    return render_template(
        'search-games.html',
        username=username,
        data=data
    )


@app.route('/search_by_type/<string:type_name>')
def search_by_type_view(type_name):
    if 'username' not in session:
        return redirect('/login')
    username = session['username']
    data = get_search_by_type(query, type_name)
    return render_template(
        'search-games.html',
        username=username,
        data=data
    )


@app.route('/logout', methods=['GET', 'POST'])
def logout():
    session.clear()
    return redirect('/login')


if __name__ == '__main__':
    # 防止 Flask debug 模式的热重载器启动两次爬虫进程
    if os.environ.get('WERKZEUG_RUN_MAIN') == 'true':
        start_background_spider()

    app.run(debug=True, host='0.0.0.0', port=5000)