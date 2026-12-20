// 大象 IM 通道插件骨架（严格遵循 agent-autoloop channel.ts 协议，零外部依赖）
// 安装路径：~/.agent-autoloop/plugins/daxiang/channel.ts
// 启用方式：在 config.json 的 channels 中配置 { "daxiang": { "use": "daxiang", "key": "...", "webhookUrl": "...", "boardUrl": "..." } }

type Card = {
  id: number;
  version: number;
  ref: string | null;
  kind: "ask" | "notice";
  state: "open" | "closed";
  title: string;
  text: string;
  options: string[];
  recommend?: number | null;
  link?: string | null;
  rule?: string;
};

type Context = {
  hub: {
    nextCard(wait: number): Promise<{ card: Card | null }>;
    delivered(card: number, version: number, ref: string | null): Promise<unknown>;
    failed(card: number, version: number, error: string): Promise<unknown>;
    answer(card: number, body: { choice: number; by: string; ref: string }): Promise<unknown>;
  };
  options: {
    webhookUrl: string;
    boardUrl?: string;
  };
  log: (line: string) => void;
  signal: AbortSignal;
};

function formatDaxiangPayload(card: Card, boardUrl?: string) {
  const header = card.kind === "ask" ? "待处理审批" : "通知";
  const lines = [
    `【${header}】#${card.id} ${card.title}`,
    ...(card.rule && card.rule !== card.title ? [`来源：${card.rule}`] : []),
    "",
    card.text,
    ...(card.options.length
      ? ["", ...card.options.map((opt, idx) => `${idx + 1}. ${opt}${card.recommend === idx ? "（推荐）" : ""}`)]
      : []),
    ...(boardUrl ? ["", `查看 PR / 多仓 Diff / 上线 SOP：${boardUrl}`] : []),
    ...(card.link ? [`快捷拍板：${card.link}`] : []),
  ];
  // 拿到公司内部大象 OpenAPI 字段规范后，仅需替换此返回体结构即可
  return { msgtype: "text", text: { content: lines.join("\n") } };
}

export default async function daxiangChannel({ hub, options, log, signal }: Context) {
  while (!signal.aborted) {
    const { card } = await hub.nextCard(50);
    if (!card) continue;
    try {
      const res = await fetch(options.webhookUrl, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(formatDaxiangPayload(card, options.boardUrl)),
      });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      await hub.delivered(card.id, card.version, card.ref ?? `dx-${card.id}`);
    } catch (err) {
      log(`daxiang send failed for card ${card.id}: ${err}`);
      await hub.failed(card.id, card.version, String(err));
    }
  }
}
