---
AIGC:
    Label: "1"
    ContentProducer: 001191440300708461136T1XGW3
    ProduceID: 7f862d3993c033b50918c2c9a1175cec_a17bd7f56e1311f18805525400d9a7a1
    ReservedCode1: v9Y1QpNX1MDzgsi1g44SmOxltVjS1SMOF5VKhCSgTXa+iIzO5SuxIyyPFFDB+xJw8/CDZNua7zuoEtNijWYcvUtAbVX7csvl+sh/YMoYpBwUEbnYhcWohwr76R6eEjiXTtieu8ANEjupTpDUsYYYpRaI905F4LU0hPH+lSCFi5TnHMkUotn1qLAoZkg=
    ContentPropagator: 001191440300708461136T1XGW3
    PropagateID: 7f862d3993c033b50918c2c9a1175cec_a17bd7f56e1311f18805525400d9a7a1
    ReservedCode2: v9Y1QpNX1MDzgsi1g44SmOxltVjS1SMOF5VKhCSgTXa+iIzO5SuxIyyPFFDB+xJw8/CDZNua7zuoEtNijWYcvUtAbVX7csvl+sh/YMoYpBwUEbnYhcWohwr76R6eEjiXTtieu8ANEjupTpDUsYYYpRaI905F4LU0hPH+lSCFi5TnHMkUotn1qLAoZkg=
---



# 账户管理 API 文档

> Base URL: `http://127.0.0.1:8765`
> 登录接口（`/api/auth/*`）返回 token 用于打印/扫描等业务操作；用户管理接口（`/api/user`、`/api/users`）无需认证

---

## 1. 登录

### `POST /api/auth/login`

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| username | string | 是 | 用户名 |
| password | string | 是 | 密码 |

**成功响应 (200)**
```json
{
  "success": true,
  "token": "abc123...",
  "user": {
    "id": 1,
    "username": "admin",
    "expire_at": "2026-12-31 23:59:59"
  }
}
```

**失败响应 (401)**
```json
{
  "success": false,
  "msg": "密码错误",
  "error_type": "wrong_password"
}
```

---

## 2. 用户管理

### `POST /api/user` — 创建 / 更新用户

有 `user_id`（或 `id`）则更新，无则创建。

**创建请求**
```json
{
  "username": "客户A",
  "password": "123456",
  "site": "上海网点",
  "notes": "VIP客户，月结",
  "expire_at": "2026-12-31 23:59:59"
}
```

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| username | string | 创建时必填 | 客户名 |
| password | string | 创建时必填 | 密码 |
| site | string | 否 | 关联网点 |
| notes | string | 否 | 备注 |
| expire_at | string | 否 | 过期时间，格式 `YYYY-MM-DD HH:MM:SS` |

**更新请求**（只传需修改的字段）
```json
{
  "user_id": 1,
  "expire_at": "2027-06-30 00:00:00",
  "notes": "已续费至2027年6月"
}
```

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| user_id (或 id) | int | 是 | 用户ID |
| username | string | 否 | 新客户名 |
| password | string | 否 | 新密码 |
| site | string | 否 | 网点 |
| notes | string | 否 | 备注 |
| expire_at | string | 否 | 过期时间；传 `""` 可清除 |

**成功响应**
```json
{
  "success": true,
  "msg": "更新成功"
}
```

---

### `GET /api/users` — 用户列表

**响应**
```json
{
  "success": true,
  "data": [
    {
      "id": 1,
      "username": "admin",
      "site": null,
      "notes": "",
      "expire_at": "2026-08-11 00:00:00",
      "created_at": "2026-06-15 10:30:00",
      "updated_at": "2026-06-20 14:00:00"
    },
    {
      "id": 2,
      "username": "客户A",
      "site": "上海网点",
      "notes": "VIP客户，月结",
      "expire_at": "2026-12-31 23:59:59",
      "created_at": "2026-06-20 15:00:00",
      "updated_at": "2026-06-20 15:00:00"
    }
  ]
}
```

---

### `DELETE /api/users/<user_id>` — 删除用户

**响应**
```json
{
  "success": true,
  "msg": "删除成功"
}
```

---

## 3. 前端对接建议

| 页面功能 | API |
|----------|-----|
| 登录 | `POST /api/auth/login`，保存返回的 token，后续请求带 `Authorization` header |
| 账户列表 | `GET /api/users`，渲染「客户名 / 备注 / 过期时间 / 操作」列 |
| 新增账户 | `POST /api/user`（不传 user_id），弹窗含客户名、密码、备注、过期时间选择器 |
| 编辑账户 | `POST /api/user`（传 user_id），弹窗预填现有值，仅提交修改项 |
| 删除账户 | `DELETE /api/users/<id>` |
| Token 过期 | 响应 `error_type: token_expired` 时跳转登录页 |

### 过期时间格式

API 接受 `YYYY-MM-DD HH:MM:SS`。前端可用 `<input type="datetime-local">` 获取 `YYYY-MM-DDTHH:MM`，提交前替换 `T` 为空格并补秒：

```javascript
const dt = document.querySelector('#expire-input').value;  // "2026-12-31T23:59"
const expire_at = dt ? dt.replace('T', ' ') + ':00' : '';
```

---

## 4. 数据库表结构

### `auth_users`

| 列 | 类型 | 说明 |
|----|------|------|
| id | INTEGER | 主键，自增 |
| username | TEXT | 客户名，唯一 |
| password_hash | TEXT | SHA256 哈希 |
| site | TEXT | 关联网点 |
| notes | TEXT | 备注 |
| expire_at | TEXT | 过期时间 |
| created_at | TEXT | 创建时间 |
| updated_at | TEXT | 更新时间 |
*（内容由AI生成，仅供参考）*
*（内容由AI生成，仅供参考）*
