import configparser
import os
import re
import sys

if "_MEI" in __file__ and "Temp" in __file__:
    BASE_DIR = os.path.dirname(os.path.realpath(sys.executable))  # 打包用
else:
    BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # 打包文件这行会出错，拿到C盘的路径


class IniConfigMgr:
    _instance = None

    @classmethod
    def 初始化(cls):
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def __init__(self):
        self.filepath = ""
        root_dir = os.path.abspath(os.getcwd())
        print(root_dir)
        self.configpath = os.path.join(root_dir, fr"{BASE_DIR}\config.ini")
        print(self.configpath)
        self.cf = configparser.ConfigParser()
        self.cf.read(self.configpath, encoding='gb2312')
        print('初始化读取ini')
    def 获取配置文件指定的值(self, sec, key):
        '''
        从配置文件中取出定义字段的值
        :param sec: 类型
        :param key: 键
        :return:
        '''
        value = self.cf.get(sec, key)
        return value

    def get_config_value(self, sec, key, default_value):
        try:
            value = self.cf.get(sec, key)
        except:
            value = default_value
            self.add_conf(sec, key, str(default_value))
        return value
    def get_conf_int(self, sec, key):
        value = self.cf.getint(sec, key)
        return value

    def add_conf(self, sec, key, value):
        if not self.cf.has_section(sec):
            self.cf.add_section(sec)
        self.cf.set(sec, key, value)

        with open(self.configpath, "w+") as f:
            self.cf.write(f)

    def rm_sec(self, sec):
        if not self.cf.has_section(sec):
            return

        self.cf.remove_section(sec)
        with open(self.configpath, "w+") as f:
            self.cf.write(f)

    def rm_conf(self, sec, key):
        if not self.cf.has_option(sec, key):
            return

        self.cf.remove_option(sec, key)
        with open(self.configpath, "w+") as f:
            self.cf.write(f)

    def remove_BOM(self, config_path):
        content = open(config_path).read()
        content = re.sub(r"\xfe\xff", "", content)
        content = re.sub(r"\xff\xfe", "", content)
        content = re.sub(r"\xef\xbb\xbf", "", content)
        open(config_path, 'w').write(content)

