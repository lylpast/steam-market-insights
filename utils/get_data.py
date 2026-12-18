import os.path
import json
from pathlib import Path

from utils.query import QueryData

def get_table_data(query_conn: QueryData):
    try:
        sql = """
            select id, title, icon, platform, release_date, review_summary, final_price,
            types, description, video_link, developer, publisher ,detail_link
            from games ORDER BY id ASC
        """
        results = query_conn.query_mysql(sql, [], 'select')  #得到的results为列表
    except Exception as e:
        print(f"从 MySQL 获取表格数据错误: {e}")
        return []

    game_dict = []
    for result in results:
        game_dict.append(
            {
                'id': result[0],
                'name': result[1],
                'icon': result[2],
                'platform': list(json.loads(result[3])) if result[3] is not None else [],  #解析 JSON 字符串：把字符串 '["win", "linux"]' 转换成Python 列表 ['win', 'linux']
                'release_date': result[4],
                'review': result[5].split('\u3002')[0] if result[5] is not None else '',  #'\u3002' 是 中文句号
                'price': result[6],
                'types': list(json.loads(result[7])) if result[7] is not None else [],
                'description': result[8],
                'detail': result[12],
                'firm': [result[10], result[11]]
            }
        )
    return game_dict


def safe_json_load(s):
    try:
        return json.loads(s)
    except (json.JSONDecodeError, TypeError):
        return {}

def get_search_data(query_conn: QueryData, title):
    try:
        search_str = title.strip() if title else ''
        if search_str:
            sql = "select * from games where title like %s"
            args = ['%' + search_str + '%']
            results_all = query_conn.query_mysql(sql, args, 'select')
        else:
            sql = "select * from games order by id asc limit 10"
            results_all = query_conn.query_mysql(sql, [], 'select')

        print(f"在 MySQL 中搜索标题: '{search_str}', 返回结果数: {len(results_all)}")

        if not results_all:
            return []

        game_list = []
        for results in results_all:
            game_dict = {
                'id': results[0],
                'name': results[1],
                'icon': results[2],
                'platform': json.loads(results[3]) if results[3] is not None else [],
                'release_date': results[4],
                'review_summary': results[5].split('\u3002')[0] if results[5] is not None else '',
                'discount': results[6],
                'original_price': results[7],
                'final_price': results[8],
                'detail_link': results[9],
                'types': json.loads(results[10]) if results[10] is not None else [],
                'description': results[11],
                'developer': results[12],
                'publisher': results[13],
                'image_link': results[14],
                'video_link': results[15],
                'review': safe_json_load(results[16]) if results[16] is not None else [],
                'sys_requirements': safe_json_load(results[17]) if results[17] is not None else []
            }
            game_list.append(game_dict)

        return game_list
    except Exception as e:
        print(f"从 MySQL 搜索数据错误: {e}")
        return []

# 数据获取
# def get_analysis_data(key):
#     file_path = os.path.join(Path(__file__).parent.parent.resolve(), 'analyzer', 'SenrenBanka.json')
#     with open(file_path, 'r', encoding='utf-8') as file:
#         data = json.load(file)[key]
#         return data
def get_analysis_data(key):
    file_path = os.path.join(Path(__file__).parent.parent.resolve(), 'analyzer', 'SenrenBanka.json')
    try:
        with open(file_path, 'r', encoding='utf-8') as file:
            return json.load(file).get(key, {})
    except (FileNotFoundError, json.JSONDecodeError):
        return {}

def get_search_by_type(query_conn: QueryData, type_name):
    try:
        search_str = f'%"{type_name}"%'

        # 4. 执行按类型搜索的 SQL
        sql = "SELECT * FROM games WHERE types LIKE %s"
        args = [search_str]
        results_all = query_conn.query_mysql(sql, args, 'select')

        print(f"在 MySQL 中搜索类型: '{type_name}', 返回结果数: {len(results_all)}")

        if not results_all:
            return []

        game_list = []
        for results in results_all:
            game_dict = {
                'id': results[0],
                'name': results[1],
                'icon': results[2],
                'platform': json.loads(results[3]) if results[3] is not None else [],
                'release_date': results[4],
                'review_summary': results[5].split('\u3002')[0] if results[5] is not None else '',
                'discount': results[6],
                'original_price': results[7],
                'final_price': results[8],
                'detail_link': results[9],
                'types': json.loads(results[10]) if results[10] is not None else [],
                'description': results[11],
                'developer': results[12],
                'publisher': results[13],
                'image_link': results[14],
                'video_link': results[15],
                'review': safe_json_load(results[16]) if results[16] is not None else [],
                'sys_requirements': safe_json_load(results[17]) if results[17] is not None else []
            }
            game_list.append(game_dict)

        return game_list

    except Exception as e:
        print(f"从 MySQL 按类型搜索数据错误: {e}")
        return []