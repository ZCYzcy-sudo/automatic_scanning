import sqlite3

# 检查主数据库
db = 'scan_data.db'
conn = sqlite3.connect(db)
cursor = conn.cursor()

print('=== 检查密钥表 ===')
cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
tables = cursor.fetchall()
print('数据库表:', [t[0] for t in tables])

print()
print('=== service_secrets 表内容 ===')
cursor.execute('SELECT id, created_at, length(private_key), length(public_key), version FROM service_secrets')
rows = cursor.fetchall()
if rows:
    for row in rows:
        print(f'  ID: {row[0]}')
        print(f'  创建时间: {row[1]}')
        print(f'  私钥长度: {row[2]}')
        print(f'  公钥长度: {row[3]}')
        print(f'  版本: {row[4]}')
        print()
        
        # 获取实际内容
        cursor.execute('SELECT private_key, public_key FROM service_secrets WHERE id = ?', (row[0],))
        data = cursor.fetchone()
        if data:
            print('  私钥前100字符:', data[0][:100] if data[0] else '空')
            print('  公钥前100字符:', data[1][:100] if data[1] else '空')
else:
    print('  表为空！')

conn.close()

print()
print('=== 检查密钥格式 ===')
if rows:
    private_key = rows[0][2]
    public_key = rows[0][3]
    print(f'  私钥长度: {private_key}')
    print(f'  公钥长度: {public_key}')
    print(f'  是否为RSA格式: {private_key > 500}')  # RSA私钥通常 > 1000 字符
