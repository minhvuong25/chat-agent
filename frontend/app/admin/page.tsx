"use client";

import React, { useEffect, useState } from "react";
import { Button, Card, Input, Typography, message } from "antd";
import { LockOutlined, SettingOutlined } from "@ant-design/icons";
import { adminLogin, getAdminToken } from "./api";

export default function AdminLogin() {
  const [shop, setShop] = useState("");
  const [password, setPassword] = useState("");
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (getAdminToken()) window.location.href = "/admin/conversations";
  }, []);

  const submit = async () => {
    setLoading(true);
    try {
      await adminLogin(shop, password);
      window.location.href = "/admin/conversations";
    } catch (e: any) {
      message.error(e.message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen flex items-center justify-center p-4">
      <Card className="w-full max-w-sm" style={{ borderRadius: 16 }}>
        <div className="text-center mb-4">
          <span className="w-12 h-12 rounded-2xl inline-flex items-center justify-center text-[22px] text-white" style={{ background: "var(--lagoon)" }}><SettingOutlined /></span>
          <h1 className="mt-3 text-[20px] font-bold">Quản trị cửa hàng</h1>
        </div>
        <Typography.Paragraph type="secondary">Nhập mã shop (bỏ trống nếu chỉ có một shop) và mật khẩu quản trị.</Typography.Paragraph>
        <Input className="mb-3" value={shop} autoFocus placeholder="Mã shop (vd: my-shop)" autoCapitalize="none"
          onChange={(e) => setShop(e.target.value)} onPressEnter={submit} />
        <Input.Password prefix={<LockOutlined />} value={password} placeholder="Mật khẩu"
          onChange={(e) => setPassword(e.target.value)} onPressEnter={submit} />
        <Button type="primary" block className="mt-4" loading={loading} onClick={submit}>Đăng nhập</Button>
        <div className="text-center mt-4"><a href="/admin/super" className="text-[13px]" style={{ color: "var(--slate)" }}>Quản trị tổng (nhà cung cấp dịch vụ)</a></div>
      </Card>
    </div>
  );
}
