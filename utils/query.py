# coding: utf-8

import os
import json
import sys
from pathlib import Path

import pymysql
from dbutils.pooled_db import PooledDB

class QueryData:
    def __init__(self):
        self.project_path = Path(__file__).parent.parent.resolve()  # 获取项目根目录，上两级
        self.mysql_pool = self.mysql_connection()  # 执行一次昂贵的初始化操作，并将结果（连接池）作为对象的持久属性保存下来，以便后续所有需要数据库连接的方法都可以高效地、反复地复用这个已经创建好的资源
        # self.hbase_pool = self.hbase_connection()

    # 创建连接池
    def mysql_connection(self):
        with open(os.path.join(self.project_path, 'config.json'), 'r', encoding='utf-8') as f:  # os.path.join() 拼接文件路径
            config = json.load(f)['mysql']
            pool = PooledDB(
                creator=pymysql,  # 使用 pymysql 连接数据库
                maxconnections=10,  # 连接池允许的最大连接数，0 和 None 表示不限制连接数
                mincached=2,  # 初始化时，连接池中至少创建的空闲的连接，0 表示不创建
                maxcached=5,  # 连接池中最多闲置的连接，0 和 None 不限制
                maxshared=3,  # 连接池中最多共享的连接数量，0 和 None 表示全部共享
                blocking=True,  # 连接池中如果没有可用连接后，是否阻塞等待。True，等待；False，不等待然后报错
                maxusage=None,  # 一个连接最多被重复使用的次数，None 表示无限制
                ping=0,  # ping MySQL 服务端，检查是否服务可用, 0=Never
                **config  # 数据库连接配置
            )
            return pool

    def query_mysql(self, sql, args,
                    method):  # sql: SQL语句、args: SQL 语句中需要填充的参数列表（数据）、method: 一个字符串，用来告诉函数这次操作的类型，比如 'select' 或 'insert'
        conn = self.mysql_pool.connection()  # 从连接池中获取连接
        try:
            with conn.cursor() as cursor:
                cursor.execute(sql, args)
                if method == 'select':
                    result = cursor.fetchall()
                    return result
                else:
                    conn.commit()  # 确保所有非查询性质的数据库操作，都能够被成功地保存下来
        except pymysql.MySQLError as e:
            print(e)
        finally:
            conn.close()  # 将连接返回连接池

