"""检查Flask路由"""
from api_server import app

print("Flask 应用路由列表：")
for rule in app.url_map.iter_rules():
    print(f"  {rule.endpoint:30} {rule.methods} {rule.rule}")
