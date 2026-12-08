import React from 'react';
import { Avatar, Button, Collapse, Tag, message as antMessage } from 'antd';
import { FileTextOutlined, LinkOutlined, RobotOutlined, LikeOutlined, LikeFilled, DislikeOutlined, DislikeFilled } from '@ant-design/icons';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { Message } from '../types/chat.types';
import { authHeaders } from '../../auth';
import ProductCards from './ProductCards';
import OrderCard from './OrderCard';

interface MessageBubbleProps {
  message: Message;
  isStreaming: boolean;
}

// Models often emit <br>; render as a line break (or a separator inside table rows)
const cleanBr = (t: string) =>
  t
    .split('\n')
    .map((l) => l.replace(/<br\s*\/?>/gi, l.trimStart().startsWith('|') ? ' · ' : '  \n'))
    .join('\n');

const MessageBubble: React.FC<MessageBubbleProps> = ({ message, isStreaming }) => {
  const { type, content, toolCall, runId, cards, sources } = message;
  const [vote, setVote] = React.useState<1 | -1 | 0>(0);
  const [reason, setReason] = React.useState('');
  const isUser = type === 'user';

  // Tool panels are a debugging aid: hidden unless NEXT_PUBLIC_SHOW_TOOL_CALLS=true
  const showTools = process.env.NEXT_PUBLIC_SHOW_TOOL_CALLS === 'true';
  const visibleCalls = !showTools ? [] : (toolCall?.calls ?? []).filter(
    (c: any) => !/^(transfer_to_|forward_message)/.test(c.name ?? '')
  );
  const waiting = type === 'ai' && isStreaming && content === '';

  const REASONS = ['Sai thông tin', 'Không đúng ý mình', 'Thiếu thông tin', 'Khác'];

  const sendVote = async (value: 1 | -1, note = '') => {
    const next = vote === value && !note ? 0 : value; // click again to undo
    try {
      const res = await fetch(`${process.env.NEXT_PUBLIC_API_BASE_URL}/chat/feedback`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', ...authHeaders() },
        body: JSON.stringify({ run_id: runId, value: next, note: next === -1 ? note : '' }),
      });
      if (!res.ok) throw new Error();
      setVote(next);
      setReason(next === -1 ? note : '');
    } catch {
      antMessage.error('Không gửi được đánh giá, vui lòng thử lại.');
    }
  };

  if (isUser) {
    return (
      <div className="flex justify-end mb-4">
        <div className="max-w-[82%] px-4 py-2.5 whitespace-pre-wrap text-[15px] leading-relaxed text-white"
             style={{ background: 'var(--ink)', borderRadius: '18px 18px 4px 18px' }}>
          {content}
        </div>
      </div>
    );
  }

  return (
    <div className="flex items-start gap-3 mb-5">
      <Avatar size={32} icon={<RobotOutlined />} className="shrink-0 mt-0.5"
              style={{ background: 'var(--lagoon-soft)', color: 'var(--lagoon)' }} />
      <div className="min-w-0 flex-1">
        {visibleCalls.length > 0 && (
          <Collapse defaultActiveKey={['0']} className="mb-2">
            {visibleCalls.map((call: any, index: number) => (
              <Collapse.Panel header={`Tool ${index + 1}: ${call.name}`} key={index}>
                <p className="mb-2">input：{JSON.stringify(call.args)}</p>
                {call.result && <p>result：{call.result}</p>}
              </Collapse.Panel>
            ))}
          </Collapse>
        )}

        {waiting ? (
          <div className="inline-block px-4 py-3 bg-white border" style={{ borderColor: 'var(--line)', borderRadius: '18px 18px 18px 4px' }}
               role="status" aria-label="Trợ lý đang trả lời">
            <span className="typing"><i /><i /><i /></span>
          </div>
        ) : (
          content && (
            <div className="inline-block max-w-full px-4 py-2.5 bg-white border text-[15px] leading-relaxed"
                 style={{ borderColor: 'var(--line)', borderRadius: '18px 18px 18px 4px' }}>
              <div className="md">
                <ReactMarkdown remarkPlugins={[remarkGfm]}>{cleanBr(content)}</ReactMarkdown>
              </div>
            </div>
          )
        )}

        {cards?.map((c, i) => (
          <div key={i} className="mt-3">
            {c.kind === 'products'
              ? <ProductCards items={c.items} />
              : <div className="flex flex-col gap-3 max-w-[420px]">{c.items.map((o: any) => <OrderCard key={o.code} order={o} />)}</div>}
          </div>
        ))}

        {!isStreaming && content && sources && sources.length > 0 && (
          <div className="mt-2 flex flex-wrap items-center gap-1.5 text-[12.5px]" style={{ color: 'var(--slate)' }}>
            <span>Nguồn:</span>
            {sources.map((s, i) => {
              const label = s.source.replace(/^web: /, '').replace(/\.(md|txt)$/, '');
              const chip = 'inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full border max-w-[220px]';
              const style = { borderColor: 'var(--line)', background: '#fff', color: 'var(--ink)' };
              return s.url ? (
                <a key={i} href={s.url} target="_blank" rel="noopener noreferrer" title={s.url}
                   className={chip + ' hover:border-[color:var(--lagoon)]'} style={style}>
                  <LinkOutlined /><span className="truncate">{label}</span>
                </a>
              ) : (
                <span key={i} className={chip} style={style}><FileTextOutlined /><span className="truncate">{label}</span></span>
              );
            })}
          </div>
        )}

        {runId && !isStreaming && content && (
          <div className="mt-1 flex gap-1">
            <Button type="text" size="small" aria-label="Câu trả lời hữu ích"
              icon={vote === 1 ? <LikeFilled /> : <LikeOutlined />} onClick={() => sendVote(1)} />
            <Button type="text" size="small" aria-label="Câu trả lời chưa tốt"
              icon={vote === -1 ? <DislikeFilled /> : <DislikeOutlined />} onClick={() => sendVote(-1)} />
          </div>
        )}
        {vote === -1 && !isStreaming && (
          <div className="mt-1 flex flex-wrap items-center gap-1.5 text-[12.5px]" style={{ color: 'var(--slate)' }}>
            <span>{reason ? 'Cảm ơn bạn đã góp ý.' : 'Chưa tốt vì:'}</span>
            {!reason && REASONS.map((r) => (
              <Tag.CheckableTag key={r} checked={false} onChange={() => sendVote(-1, r)}
                style={{ border: '1px solid var(--line)', background: '#fff', borderRadius: 999, padding: '2px 10px' }}>{r}</Tag.CheckableTag>
            ))}
          </div>
        )}
      </div>
    </div>
  );
};

export default MessageBubble;
