"""
测试打印接口 - 显示详细错误
"""
import requests
import json

def test():
    base_url = "http://127.0.0.1:8765"
    
    # 1. 登录
    print("1. 登录...")
    resp = requests.post(f"{base_url}/api/auth/login", json={"username":"admin","password":"admin"})
    print(f"   状态码: {resp.status_code}")
    
    if resp.status_code != 200:
        print(f"   登录失败: {resp.text}")
        return
    
    token = resp.json().get("token")
    print(f"   Token: {token[:30]}...")
    
    # 2. 调用打印接口
    print("\n2. 调用打印接口...")
    headers = {"Authorization": f"Bearer {token}"}
    data = {
        "waybill_id": "JT2182377532341",
        "three_code": "432 K841-00 005",
        "wd_name": "测试网点",
        "sjr_name": "测试收件人",
        "sjr_phone": "13900139000",
        "sjr_addr": "测试地址",
        "jjr_name": "测试寄件人",
        "jjr_phone": "13900139000",
        "jjr_addr": "测试寄件地址",
        "kh_name": "测试客户",
        "pjy_name": "测试派件员",
        "cz_name": "测试操作单位",
        "cz_date": "2026-06-16 10:00:00",
        "bz": "测试备注",
    }
    
    resp = requests.post(f"{base_url}/api/print/generate", json=data, headers=headers, timeout=60)
    print(f"   状态码: {resp.status_code}")
    
    result = resp.json()
    print(f"\n3. 响应内容:")
    print(json.dumps(result, indent=2, ensure_ascii=False))
    
    if not result.get("success"):
        print(f"\n❌ 错误详情: {result.get('error_detail', 'N/A')}")

if __name__ == "__main__":
    test()