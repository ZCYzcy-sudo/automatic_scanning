import datetime
import time
import traceback
import os
import json
import sys
import pandas as pd
from colorama import init

init(autoreset=True)

if "_MEI" in __file__ and "Temp" in __file__:
    BASE_DIR = os.path.dirname(os.path.realpath(sys.executable))  # 打包用
else:
    BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # 打包文件这行会出错，拿到C盘的路径


def _print(*args):
    '''
    高亮打印
    '''
    strvar = ''
    for i in args:
        if not isinstance(i, str):
            i = json.dumps(i, ensure_ascii=False)
        strvar += i + ' '
    strvar.strip()
    print('\033[1;37;40m%s\033[0m' % strvar)

def logrizi(type, msg):
    try:
        date = datetime.datetime.now().date()
        if not os.path.exists(f'./log/{date}'):
            os.makedirs(f'./log/{date}')
        with open(f'log/{date}/{type}详细日志{date}.txt', 'a', encoding='utf-8') as f:
            f.write(f'{datetime.datetime.now()} ---- str{msg}\n')
    except Exception as e:
        error_log(e)
def error_log(e, msg=None):
    try:
        error = traceback.format_exc()  # 获取堆栈追踪的字符串描述
        error_line = e.__traceback__.tb_lineno  # 报错行数
        t = time.strftime('%Y-%m-%d %H:%M:%S', time.localtime())
        content = "{}--{} {} {}\n备注: {}".format(t, str(e), error_line, error, str(msg))
        _print('error_log', msg)
        _print(str(e), " ", content)
        error_file = e.__traceback__.tb_frame.f_globals["__file__"]
        if "/" in error_file:
            error_file = error_file.split("/")[-1]
        elif "\\" in error_file:
            error_file = error_file.split("\\")[-1]
        date = datetime.datetime.now().date()
        error_dir = r"{}\error_log\{}\{}_error.log".format(BASE_DIR, date, error_file)
        error_di = r"{}\error_log\{}".format(BASE_DIR, date)

        if not os.path.exists(error_di):
            os.makedirs(error_di)
        with open(error_dir, 'a+', encoding='utf-8') as f:
            f.write(content)
    except Exception as e:
        _print(e)


def logrizi(type, msg):
    try:
        date = datetime.datetime.now().date()
        if not os.path.exists(f'./log/{date}'):
            os.makedirs(f'./log/{date}')
        with open(f'log/{date}/{type}详细日志{date}.txt', 'a', encoding='utf-8') as f:
            f.write(f'{datetime.datetime.now()} ---- str{msg}\n')
    except Exception as e:
        error_log(e)


def get_xlsx_connect():
    path = f"{BASE_DIR}/kh_config.xlsx"
    df = pd.read_excel(path)
    length = df.shape[0]
    dic = {}
    for i in range(length):
        print(df.iloc[i])
        dic[df.iloc[i]["商家名称"]] = df.iloc[i]['重量']
    return dic


if __name__ == '__main__':
    dic = get_xlsx_connect()
    print(dic)
