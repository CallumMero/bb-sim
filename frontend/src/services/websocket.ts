import type { WebSocketEnvelope } from "../types/simulation";

type MessageHandler = (message: WebSocketEnvelope) => void;

function defaultWebSocketBase(): string {
  const apiBase = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? "http://localhost:8000/api";
  try {
    const parsedApiUrl = new URL(apiBase, window.location.origin);
    const protocol = parsedApiUrl.protocol === "https:" ? "wss:" : "ws:";
    return `${protocol}//${parsedApiUrl.host}`;
  } catch {
    const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
    return `${protocol}//${window.location.host}`;
  }
}

export class SeasonWebSocketClient {
  private socket: WebSocket | null = null;
  private reconnectTimer: number | null = null;
  private reconnectAttempts = 0;
  private closedByUser = false;
  private currentSeasonId: number | null = null;
  private currentOnMessage: MessageHandler | null = null;
  private currentOnOpen: (() => void) | null = null;
  private currentOnClose: (() => void) | null = null;

  private clearReconnectTimer(): void {
    if (this.reconnectTimer !== null) {
      window.clearTimeout(this.reconnectTimer);
      this.reconnectTimer = null;
    }
  }

  private scheduleReconnect(): void {
    if (this.closedByUser || this.currentSeasonId === null || this.currentOnMessage === null) {
      return;
    }
    if (this.reconnectTimer !== null) {
      return;
    }
    const baseDelayMs = 500;
    const backoffDelayMs = Math.min(10_000, baseDelayMs * 2 ** this.reconnectAttempts);
    this.reconnectAttempts += 1;
    this.reconnectTimer = window.setTimeout(() => {
      this.reconnectTimer = null;
      this.openSocket();
    }, backoffDelayMs);
  }

  private openSocket(): void {
    if (this.currentSeasonId === null || this.currentOnMessage === null) {
      return;
    }
    const configuredBase = (import.meta.env.VITE_WS_BASE_URL as string | undefined)?.trim();
    const wsBase = configuredBase && configuredBase.length > 0 ? configuredBase : defaultWebSocketBase();
    const nextSocket = new WebSocket(`${wsBase}/ws/seasons/${this.currentSeasonId}`);
    this.socket = nextSocket;

    nextSocket.onopen = () => {
      this.reconnectAttempts = 0;
      this.currentOnOpen?.();
    };

    nextSocket.onclose = () => {
      this.socket = null;
      this.currentOnClose?.();
      this.scheduleReconnect();
    };

    nextSocket.onmessage = (event: MessageEvent<string>) => {
      try {
        const payload = JSON.parse(event.data) as WebSocketEnvelope;
        this.currentOnMessage?.(payload);
      } catch (error) {
        console.error("Failed to parse websocket payload", error);
      }
    };
  }

  connect(seasonId: number, onMessage: MessageHandler, onOpen?: () => void, onClose?: () => void): void {
    this.disconnect();
    this.closedByUser = false;
    this.currentSeasonId = seasonId;
    this.currentOnMessage = onMessage;
    this.currentOnOpen = onOpen ?? null;
    this.currentOnClose = onClose ?? null;
    this.openSocket();
  }

  disconnect(): void {
    this.closedByUser = true;
    this.clearReconnectTimer();
    if (this.socket !== null) {
      this.socket.close();
      this.socket = null;
    }
    this.currentSeasonId = null;
    this.currentOnMessage = null;
    this.currentOnOpen = null;
    this.currentOnClose = null;
    this.reconnectAttempts = 0;
  }

  send(message: string): void {
    if (this.socket?.readyState === WebSocket.OPEN) {
      this.socket.send(message);
    }
  }
}

export const seasonWebSocketClient = new SeasonWebSocketClient();
