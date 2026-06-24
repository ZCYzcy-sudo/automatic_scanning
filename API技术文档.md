# API 技术文档

## 1. 服务基本信息

| 项目 | 说明 |
|------|------|
| 服务名称 | automatic-scanning-api |
| 版本 | 2.1 |
| 基础URL | `http://服务器IP:8765` |
| 认证方式 | Bearer Token |
| 编码格式 | UTF-8 |

---

## 2. 认证说明

### 2.1 Token获取

登录成功后返回 `token`，有效期为 **3天**。

### 2.2 Token使用

所有需要认证的接口，请求头需携带：
```http
Authorization: Bearer <token>
```

### 2.3 Token过期

- Token过期后调用接口会返回 `401 Unauthorized`
- 需要重新登录获取新Token

### 2.4 账号过期机制（购买时长制）

本系统采用**购买时长制**，每个账号都有有效期：

| 项目 | 说明 |
|------|------|
| 过期时间字段 | `expire_at` |
| 时间格式 | `YYYY-MM-DD HH:MM:SS` |
| 验证时机 | 登录时 + 每次API请求时 |
| 过期提示 | `账号已过期，请联系管理员` |

**过期验证流程**：
1. 用户登录时，检查账号是否过期
2. 每次API请求时，验证Token的同时检查账号是否过期
3. 账号过期后，无法登录，也无法调用任何需要认证的接口

**续费方式**：
- 通过 `POST /api/user` 接口更新 `expire_at` 字段即可续费

---

## 3. 接口列表

### 3.1 公开接口（无需认证）

| 接口路径 | HTTP方法 | 功能描述 |
|----------|----------|----------|
| `/api/auth/login` | POST | 用户登录 |
| `/api/status` | GET | 系统状态（含健康检查） |
| `/api/health` | GET | 健康检查（简化版） |
| `/api/events` | GET | SSE实时日志流 |

### 3.2 需要认证的接口

| 接口路径 | HTTP方法 | 功能描述 |
|----------|----------|----------|
| `/api/auth/logout` | POST | 用户登出 |
| `/api/user` | POST | 创建/更新用户 |
| `/api/users` | GET | 获取用户列表 |
| `/api/users/<id>` | DELETE | 删除用户 |
| `/api/scan` | POST | 扫码入库 |
| `/api/account` | POST | 保存账号配置 |

---

## 4. 接口详细说明

### 4.1 登录接口

**接口路径**: `POST /api/auth/login`

**请求体**:
```json
{
  "username": "string (必填，用户名)",
  "password": "string (必填，密码)"
}
```

**成功响应** (200):
```json
{
  "ok": true,
  "msg": "登录成功",
  "token": "string (32位随机Token)",
  "expires_at": "string (Token过期时间，格式: YYYY-MM-DD HH:MM:SS)",
  "username": "string (用户名)",
  "site": "string (关联网点，可为空)"
}
```

**失败响应** (401):
```json
// 用户不存在
{"ok": false, "msg": "用户不存在"}

// 密码错误
{"ok": false, "msg": "密码错误"}

// 账号已过期
{"ok": false, "msg": "账号已过期，请联系管理员"}
```

**使用示例**:
```javascript
// 前端调用示例
fetch('/api/auth/login', {
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify({ username: 'admin', password: '123456' })
})
.then(res => res.json())
.then(data => {
  if (data.ok) {
    localStorage.setItem('token', data.token);
    localStorage.setItem('expires_at', data.expires_at);
  }
});
```

---

### 4.2 登出接口

**接口路径**: `POST /api/auth/logout`

**请求头**:
```http
Authorization: Bearer <token>
```

**请求体**: 无

**成功响应** (200):
```json
{
  "ok": true,
  "msg": "登出成功"
}
```

**使用示例**:
```javascript
fetch('/api/auth/logout', {
  method: 'POST',
  headers: { 
    'Content-Type': 'application/json',
    'Authorization': 'Bearer ' + localStorage.getItem('token')
  }
})
.then(res => res.json())
.then(data => {
  localStorage.removeItem('token');
  localStorage.removeItem('expires_at');
});
```

---

### 4.3 创建/更新用户

**接口路径**: `POST /api/user`

**请求头**:
```http
Authorization: Bearer <token>
```

**请求体**:
```json
{
  "user_id": "number (可选，有此字段则更新，无则创建)",
  "username": "string (创建时必填，用户名)",
  "password": "string (创建时必填，更新时可选)",
  "site": "string (可选，关联网点名称)",
  "expire_at": "string (可选，账号过期时间，格式: YYYY-MM-DD HH:MM:SS)"
}
```

**购买时长示例**：
| 购买时长 | expire_at 值（假设当前时间 2026-06-11） |
|----------|----------------------------------------|
| 1个月 | `2026-07-11 23:59:59` |
| 3个月 | `2026-09-11 23:59:59` |
| 6个月 | `2026-12-11 23:59:59` |
| 1年 | `2027-06-11 23:59:59` |
| 永久 | 不设置或设置为很远的未来时间 |

**成功响应** (200/201):
```json
{
  "ok": true,
  "msg": "创建成功" 或 "更新成功",
  "user": {
    "id": "number",
    "username": "string",
    "site": "string",
    "expire_at": "string",
    "created_at": "string",
    "updated_at": "string"
  }
}
```

**失败响应** (400):
```json
{
  "ok": false,
  "msg": "错误信息"
}
```

**使用示例**:
```javascript
// 创建用户
fetch('/api/user', {
  method: 'POST',
  headers: { 
    'Content-Type': 'application/json',
    'Authorization': 'Bearer ' + token
  },
  body: JSON.stringify({
    username: 'newuser',
    password: '123456',
    site: '义乌新凌云集散点',
    expire_at: '2026-12-31 23:59:59'
  })
});

// 更新用户
fetch('/api/user', {
  method: 'POST',
  headers: { 
    'Content-Type': 'application/json',
    'Authorization': 'Bearer ' + token
  },
  body: JSON.stringify({
    user_id: 1,
    password: 'newpassword',
    expire_at: '2027-12-31 23:59:59'
  })
});
```

---

### 4.4 获取用户列表

**接口路径**: `GET /api/users`

**请求头**:
```http
Authorization: Bearer <token>
```

**请求参数**: 无

**成功响应** (200):
```json
{
  "ok": true,
  "data": [
    {
      "id": "number",
      "username": "string",
      "site": "string",
      "expire_at": "string",
      "created_at": "string",
      "updated_at": "string"
    }
  ]
}
```

**使用示例**:
```javascript
fetch('/api/users', {
  method: 'GET',
  headers: { 'Authorization': 'Bearer ' + token }
})
.then(res => res.json())
.then(data => {
  console.log(data.data); // 用户列表
});
```

---

### 4.5 删除用户

**接口路径**: `DELETE /api/users/<id>`

**请求头**:
```http
Authorization: Bearer <token>
```

**路径参数**: `id` - 用户ID

**成功响应** (200):
```json
{
  "ok": true,
  "msg": "删除成功"
}
```

**失败响应** (404):
```json
{
  "ok": false,
  "msg": "用户不存在"
}
```

**使用示例**:
```javascript
fetch('/api/users/1', {
  method: 'DELETE',
  headers: { 'Authorization': 'Bearer ' + token }
});
```

---

### 4.6 扫码入库

**接口路径**: `POST /api/scan`

**请求头**:
```http
Authorization: Bearer <token>
```

**请求体**:
```json
{
  "code": "string (必填，面单条码)"
}
```

**成功响应** (200):
```json
{
  "ok": true,
  "code": "string (条码)",
  "msg": "扫描成功 #N"
}
```

**失败响应** (400):
```json
{
  "ok": false,
  "msg": "错误信息"
}
```

**使用示例**:
```javascript
fetch('/api/scan', {
  method: 'POST',
  headers: { 
    'Content-Type': 'application/json',
    'Authorization': 'Bearer ' + token
  },
  body: JSON.stringify({ code: 'JT1234567890123' })
});
```

---

### 4.7 保存账号配置

**接口路径**: `POST /api/account`

**请求头**:
```http
Authorization: Bearer <token>
```

**请求体**:
```json
{
  "site": "string (必填，网点名称)",
  "jms_account": "string (必填，JMS账号)",
  "jms_password": "string (必填，JMS密码)",
  "token": "string (必填，Token)"
}
```

**成功响应** (200):
```json
{
  "ok": true,
  "msg": "账号配置已保存",
  "site": "string"
}
```

**使用示例**:
```javascript
fetch('/api/account', {
  method: 'POST',
  headers: { 
    'Content-Type': 'application/json',
    'Authorization': 'Bearer ' + token
  },
  body: JSON.stringify({
    site: '义乌新凌云集散点',
    jms_account: 'LS0579048031',
    jms_password: 'password123',
    token: 'abc123xyz'
  })
});
```

---

### 4.8 系统状态

**接口路径**: `GET /api/status`

**请求头**: 无（公开接口）

**成功响应** (200):
```json
{
  "ok": true,
  "service": "automatic-scanning-api",
  "status": "running",
  "health": "healthy",
  "scan_count": "number (累计扫码次数)",
  "unprinted_count": "number (未打印面单数)",
  "account_count": "number (配置的账号数量)",
  "account_sites": "array (网点名称列表)",
  "default_account": "object (默认账号配置)",
  "recent_logs": "array (最近20条日志)"
}
```

**使用示例**:
```javascript
fetch('/api/status')
.then(res => res.json())
.then(data => {
  console.log('扫码次数:', data.scan_count);
  console.log('健康状态:', data.health);
});
```

---

### 4.9 健康检查

**接口路径**: `GET /api/health`

**请求头**: 无（公开接口）

**成功响应** (200):
```json
{
  "ok": true,
  "service": "automatic-scanning-api",
  "status": "running",
  "health": "healthy"
}
```

**使用示例**:
```javascript
fetch('/api/health')
.then(res => res.json())
.then(data => {
  if (data.ok && data.health === 'healthy') {
    console.log('服务正常');
  }
});
```

---

### 4.10 SSE实时日志流

**接口路径**: `GET /api/events`

**请求头**: 无（公开接口）

**响应类型**: `text/event-stream`

**响应格式**:
```
data: {"time": "14:03:28", "msg": "✅ 登录成功"}
```

**使用示例**:
```javascript
const eventSource = new EventSource('/api/events');
eventSource.onmessage = function(event) {
  const data = JSON.parse(event.data);
  console.log(data.time, data.msg);
};
eventSource.onerror = function() {
  eventSource.close();
};
```

---

## 5. 错误码说明

| HTTP状态码 | 说明 | 处理建议 |
|------------|------|----------|
| 400 | 请求参数错误 | 检查请求体字段是否完整、格式是否正确 |
| 401 | 未授权/Token无效/账号过期 | 重新登录获取新Token，或联系管理员续费 |
| 404 | 资源不存在 | 检查URL路径和参数是否正确 |
| 500 | 服务器内部错误 | 联系后端开发人员排查 |

### 401 错误详细说明

| 错误信息 | 原因 | 解决方案 |
|----------|------|----------|
| `Token为空` | 请求头未携带Token | 添加 `Authorization: Bearer <token>` |
| `Token不存在或已失效` | Token已登出或不存在 | 重新登录 |
| `Token已过期，请重新登录` | Token超过24小时有效期 | 重新登录 |
| `账号已过期，请联系管理员` | 账号有效期已到期 | 联系管理员续费 |

---

## 6. 通用响应格式

### 成功响应
```json
{
  "ok": true,
  "msg": "操作成功",
  "data": {} // 或其他字段
}
```

### 失败响应
```json
{
  "ok": false,
  "msg": "错误描述信息"
}
```

---

## 7. 注意事项

1. **Token有效期**: 3天，过期后需重新登录
2. **账号有效期**: 购买时长制，过期后需联系管理员续费
3. **双重验证**: 每次请求同时验证Token有效期和账号有效期
4. **请求格式**: 所有POST请求需设置 `Content-Type: application/json`
5. **字符编码**: 统一使用UTF-8编码
6. **SSE连接**: 实时日志使用SSE，断开后会自动重连
7. **时间格式**: 所有时间字段使用 `YYYY-MM-DD HH:MM:SS` 格式

---

## 8. 部署说明

### 本地开发环境
- 基础URL: `http://127.0.0.1:8765`

### 生产环境
- 基础URL: `http://服务器公网IP:8765`
- 安全组配置: 开放8765端口

---

**文档版本**: v2.2  
**生成日期**: 2026-06-11  
**更新内容**: 添加账号过期机制（购买时长制）说明  
**适用前端**: 所有前端框架（Vue/React/原生JS）