import sqlite3

# 检查主数据库
db = 'scan_data.db'
conn = sqlite3.connect(db)
cursor = conn.cursor()

print('=== 检查 service_secrets 表结构 ===')
cursor.execute("PRAGMA table_info(service_secrets)")
columns = cursor.fetchall()
print('列信息:')
for col in columns:
    print(f'  {col[1]} ({col[2]})')

print()
print('=== 表内容 ===')
cursor.execute('SELECT * FROM service_secrets')
rows = cursor.fetchall()
if rows:
    for row in rows:
        print(f'  行: {row}')
else:
    print('  表为空')

conn.close()
