"""
测试打印图片生成接口
"""
import requests
import json
import sys

def test_print_generate():
    # 配置
    base_url = "http://127.0.0.1:8765"
    
    # 1. 先登录获取 token
    print("1. 登录获取 token...")
    login_data = {
        "username": "admin",
        "password": "admin"
    }
    
    try:
        login_resp = requests.post(
            f"{base_url}/api/auth/login",
            json=login_data,
            timeout=10
        )
        print(f"   登录响应状态: {login_resp.status_code}")
        
        if login_resp.status_code != 200:
            print(f"   登录失败: {login_resp.text}")
            return False
            
        login_result = login_resp.json()
        if not login_result.get("success"):
            print(f"   登录失败: {login_result.get('msg')}")
            return False
            
        token = login_result.get("token")
        print(f"   获取 token 成功: {token[:20]}...")
        
    except Exception as e:
        print(f"   登录异常: {e}")
        return False
    
    # 2. 调用打印图片生成接口
    print("\n2. 调用打印图片生成接口...")
    print_data = {
        "waybill_id": "JT2182377532341",
        "three_code": "432 K841-00 005",
        "wd_name": "测试网点名称",
        "sjr_name": "测试收件人",
        "sjr_phone": "13900139000",
        "sjr_addr": "测试收件人地址",
        "jjr_name": "测试寄件人",
        "jjr_phone": "13900139000",
        "jjr_addr": "测试寄件人地址",
        "kh_name": "测试客户名称",
        "pjy_name": "测试收派员",
        "cz_name": "测试操作单位",
        "cz_date": "2026-06-16 10:00:00",
        "bz": "测试备注",
    }
    
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json"
    }
    
    try:
        print_resp = requests.post(
            f"{base_url}/api/print/generate",
            json=print_data,
            headers=headers,
            timeout=30  # 图片生成可能需要较长时间
        )
        print(f"   打印接口响应状态: {print_resp.status_code}")
        
        if print_resp.status_code != 200:
            print(f"   请求失败: {print_resp.text}")
            return False
            
        result = print_resp.json()
        print(f"   响应结果: success={result.get('success')}")
        print(f"   消息: {result.get('msg')}")
        
        if result.get("success"):
            image_size = result.get("image_size")
            print(f"   图片大小: {image_size} bytes")
            print(f"   图片 base64 长度: {len(result.get('image_base64', ''))}")
            print("\n✅ 测试成功！")
            return True
        else:
            print(f"   错误详情: {result.get('error_detail', 'N/A')}")
            return False
            
    except Exception as e:
        print(f"   调用异常: {e}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == "__main__":
    success = test_print_generate()
    sys.exit(0 if success else 1)