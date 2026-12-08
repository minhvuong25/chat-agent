import React from 'react';
import { Layout, Menu } from 'antd';
import NewChatButton from './NewChatButton';
import { useLayoutContext } from '../layout-context'


interface SiderComponentProps {
  collapsed: boolean;
  onCollapse: (collapsed: boolean) => void;
  sessions: Array<{ threadId: string; name: string; lastUpdated: number }>;
  handleDeleteSession: (threadId: string) => void;
  handlerNewChat: () => void;
  items: Array<{ key: string; label: React.ReactNode }>;
  onSelectSession: (key: string) => void;
}

const { Sider } = Layout;

const SiderComponent: React.FC<SiderComponentProps> = ({ 
  collapsed, 
  onCollapse, 
  sessions, 
  handleDeleteSession, 
  handlerNewChat, 
  items,
  onSelectSession
}) => {
  const { currentThreadId, setCurrentThreadId } = useLayoutContext()

  return (
    <Sider
      theme="light"
      trigger={null}
      collapsible
      collapsed={collapsed}
      onCollapse={onCollapse}
      breakpoint="lg"
      onBreakpoint={(broken) => onCollapse(broken)}
      collapsedWidth={0}
      width={248}
      style={{ borderRight: "1px solid var(--line)" }}
    >
      <div className="pt-4">
        <NewChatButton collapsed={false} onClick={handlerNewChat} />
      </div>
      {!collapsed && (
        <div className="px-4 pt-2 pb-1 text-[11.5px] uppercase tracking-wide" style={{ color: "var(--slate)" }}>
          Lịch sử
        </div>
      )}
      {!collapsed && (
        <Menu
          theme="light"
          className="max-h-[calc(100vh-160px)] overflow-y-auto !border-0"
          defaultSelectedKeys={[currentThreadId]}
          selectedKeys={[currentThreadId]}
          mode="inline"
          items={items}
          onSelect={({ key }) => {
            onSelectSession(key);
          }}
        />
      )}
    </Sider>
  );
};

export default SiderComponent;