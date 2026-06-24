# API 响应签名技术文档

## 概述

为确保API响应数据的完整性和真实性，服务端对所有接口响应进行签名。前端收到响应后，可使用公钥验证签名，确认数据未被篡改。

---

## 响应数据结构

### 标准响应格式

所有API响应均包含以下字段：

| 字段名 | 类型 | 说明 |
|--------|------|------|
| `success` | boolean | 请求是否成功 |
| `msg` | string | 提示信息 |
| `signature` | string | HMAC-SHA256签名（Base64编码） |
| `timestamp` | number | 签名时间戳（Unix时间戳） |
| `public_key` | string | 公钥（用于验证签名） |
| `...` | any | 业务数据字段 |

### 示例响应

```json
{
  "success": true,
  "msg": "登录成功",
  "token": "abc123xyz",
  "username": "admin",
  "signature": "kU63R/J6Y5hq+3nqvmXbZfiyauC4vFlrJWtgIOmNytolsObGKa...",
  "timestamp": 1781228563,
  "public_key": "-----BEGIN PUBLIC KEY-----\nMIIBIjANBgkqhkiG9w0BAQEFAAOCAQ8AMIIBCgKCAQEAxxdb3/W1s16RFrd0zua0\nBrFFIpFK/S/TDM2nbmx0Y4l/TcCtmsTKfKnDVF5Y3OUnyvLdZAufL6X+qh+sWRiA\na1NsG5jKn2xgO2STEznjTnEZUiTtlOfY6BeqENbU00VXSDh6e2pisdAPFB3EcFZ5\naA57EAiFaDfnIXle3ggvH7/2XRAQjt+otcyaAtiSlTVrfHhPIx5E4/sKPGWwXnJA\niv4GE9KTUTWL2JurxGp3wAa/c+3lRvwfHYo30yIfD7tqsEAeSu+rtMsOhSCaCB8K\nqDK9ddaTFxRVgM4rT9Hebny/t5CL+P7ES8dw1DGmA2BKafWulQ9tz9MqebqBQd0o\nXwIDAQAB\n-----END PUBLIC KEY-----"
}
```

---

## 签名机制

### 签名算法

服务端使用 **RSA-SHA256** 非对称加密算法对响应数据进行签名：

1. **签名数据体** = 原始业务数据 + `timestamp`（不含 `signature` 和 `public_key`）
2. **签名计算** = RSA-SHA256签名(服务端私钥, JSON.stringify(签名数据体))
3. **签名输出** = Base64编码(签名结果)

### 签名数据体示例

假设原始数据为：
```json
{"success": true, "msg": "hello"}
```

签名时使用的数据体为：
```json
{"msg":"hello","success":true,"timestamp":1781228563}
```

> **注意**：
> - JSON序列化时使用 `sort_keys=true` 确保字段顺序一致，`separators=(",",":")` 移除空格
> - 签名时不包含 `public_key` 字段

---

## 前端验证流程

### 验证步骤

1. **提取签名**：从响应中获取 `signature` 字段
2. **构建验证数据**：移除 `signature` 字段，保留其余所有字段
3. **重新计算签名**：使用与服务端相同的算法计算签名
4. **比对签名**：比较计算结果与响应中的 `signature` 是否一致

### 前端验证代码示例（JavaScript）

```javascript
/**
 * 验证API响应签名
 * @param {Object} responseData - 完整的响应数据对象
 * @returns {boolean} - 签名是否有效
 */
async function verifySignature(responseData) {
    // 1. 提取签名和公钥
    const signatureBase64 = responseData.signature;
    const publicKeyPem = responseData.public_key;

    // 2. 构建验证数据（移除signature和public_key字段）
    const verifyData = { ...responseData };
    delete verifyData.signature;
    delete verifyData.public_key;

    // 3. 按服务端方式序列化（sort keys + compact）
    const jsonString = JSON.stringify(verifyData, Object.keys(verifyData).sort());

    // 4. 使用Web Crypto API进行RSA验签
    try {
        // 导入公钥
        const publicKey = await importPublicKey(publicKeyPem);

        // 编码数据
        const encoder = new TextEncoder();
        const dataBuffer = encoder.encode(jsonString);
        const signatureBuffer = base64ToArrayBuffer(signatureBase64);

        // 验证签名
        const result = await crypto.subtle.verify(
            {
                name: 'RSA-SSA',
                hash: 'SHA-256'
            },
            publicKey,
            signatureBuffer,
            dataBuffer
        );

        return result;
    } catch (error) {
        console.error('签名验证失败:', error);
        return false;
    }
}

/**
 * 导入RSA公钥
 * @param {string} pem - PEM格式的公钥
 * @returns {Promise<CryptoKey>} - 公钥对象
 */
async function importPublicKey(pem) {
    // 移除PEM头尾和空白
    const pemContents = pem
        .replace('-----BEGIN PUBLIC KEY-----', '')
        .replace('-----END PUBLIC KEY-----', '')
        .replace(/\s/g, '');

    // Base64解码
    const binaryDer = atob(pemContents);
    const binaryDerArray = new Uint8Array(binaryDer.length);
    for (let i = 0; i < binaryDer.length; i++) {
        binaryDerArray[i] = binaryDer.charCodeAt(i);
    }

    // 导入密钥
    return await crypto.subtle.importKey(
        'spki',
        binaryDerArray.buffer,
        {
            name: 'RSA-SSA',
            hash: 'SHA-256'
        },
        true,
        ['verify']
    );
}

/**
 * Base64转ArrayBuffer
 */
function base64ToArrayBuffer(base64) {
    const binaryString = atob(base64);
    const bytes = new Uint8Array(binaryString.length);
    for (let i = 0; i < binaryString.length; i++) {
        bytes[i] = binaryString.charCodeAt(i);
    }
    return bytes.buffer;
}

// 使用示例
async function fetchAndVerify(url, options = {}) {
    const response = await fetch(url, options);
    const data = await response.json();

    // 验证签名
    const isValid = await verifySignature(data);
    if (!isValid) {
        console.warn('⚠️ 响应签名验证失败，数据可能被篡改');
        throw new Error('Signature verification failed');
    }

    return data;
}
```

---

## 接口列表

### 已启用签名的接口

| 接口路径 | HTTP方法 | 说明 |
|----------|----------|------|
| `/` | GET | API入口说明 |
| `/api/health` | GET | 健康检查 |
| `/api/status` | GET | 系统状态 |
| `/api/auth/login` | POST | 用户登录 |
| `/api/auth/logout` | POST | 用户登出 |
| `/api/user` | POST | 创建/更新用户 |
| `/api/users` | GET/DELETE | 用户列表/删除用户 |
| `/api/scan` | POST | 扫码入库 |
| `/api/account` | POST | 账号配置 |

### 认证失败响应

当token失效或验证失败时，响应包含错误类型标识：

```json
{
  "success": false,
  "msg": "请重新登录",
  "error_type": "auth_failed",
  "signature": "...",
  "timestamp": 1781228563,
  "public_key": "..."
}
```

**错误类型说明**：

| error_type | 含义 | 前端处理建议 |
|------------|------|-------------|
| `auth_failed` | 登录场景token失效 | 提示"请重新登录" |
| `token_expired` | 拉面单场景token失效 | 提示"请重新获取Token" |
| `wrong_password` | 密码错误 | 提示"密码错误" |

---

## 安全性说明

### 密钥管理

- 服务端使用 **RSA-2048** 非对称加密
- 私钥存储于 SQLite 数据库，永不下发
- 公钥随每个响应返回，前端用于验签
- 首次启动时自动生成密钥对，持久化到数据库，重启后使用相同密钥

### 注意事项

1. **公钥用于验证**：公钥不用于加密，仅用于验证签名
2. **时间戳校验**：前端可检查 `timestamp` 判断响应是否过期（建议容忍5分钟内）
3. **HTTPS传输**：确保使用HTTPS，防止中间人攻击
4. **签名失败处理**：签名验证失败时，前端应拒绝使用数据并提示用户

---

## 测试示例

### 使用 curl 测试

```bash
# 测试健康检查接口
curl http://127.0.0.1:8765/api/health

# 响应示例（格式化后）：
{
  "health": "healthy",
  "service": "automatic-scanning-api",
  "status": "running",
  "success": true,
  "signature": "kU63R/J6Y5hq+3nqvmXbZfiyauC4vFlrJWtgIOmNytolsObGKa...",
  "timestamp": 1781228563,
  "public_key": "-----BEGIN PUBLIC KEY-----\nMIIBIjANBgkqhkiG9w0BAQEFAAOCAQ8AMIIBCgK...\n-----END PUBLIC KEY-----"
}
```

---

## 服务端实现参考

### 核心代码位置

- **签名服务**：`services/crypto_service.py`
  - `CryptoService.sign_response(data)` - 对响应数据签名
  - `CryptoService.sign_data(data)` - 计算RSA签名
  - `CryptoService.get_public_key()` - 获取RSA公钥
  - `CryptoService.verify_signature(data, sig)` - 验证签名
  - 密钥存储于数据库表 `service_secrets`

- **响应封装**：`api_server.py`
  - `jsonify_signed(data)` - 返回带签名的JSON响应
  - 所有接口均使用 `jsonify_signed` 返回数据

---

**文档版本**: v2.0  
**更新内容**: 改用RSA非对称加密，支持前端验签  
**生成时间**: 2026-06-12  
**适用服务**: automatic-scanning-api v2.1