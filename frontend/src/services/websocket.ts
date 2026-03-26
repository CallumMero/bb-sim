import type { WebSocketEnvelope } from "../types/simulation";

type MessageHandler = (message: WebSocketEnvelope) => void;

export class SeasonWebSocketClient {
  private socket: WebSocket | null = null;

  connect(seasonId: number, onMessage: MessageHandler, onOpen?: () => void, onClose?: () => void): void {
    this.disconnect();
    const wsBase = (import.meta.env.VITE_WS_BASE_URL as string | undefined) ?? "ws://localhost:8000";
    this.socket = new WebSocket(`${wsBase}/ws/seasons/${seasonId}`);
    this.socket.onopen = () => {
      onOpen?.();
    };
    this.socket.onclose = () => {
      onClose?.();
    };
    this.socket.onmessage = (event: MessageEvent<string>) => {
      try {
        const payload = JSON.parse(event.data) as WebSocketEnvelope;
        onMessage(payload);
      } catch (error) {
        console.error("Failed to parse websocket payload", error);
      }
    };
  }

  disconnect(): void {
    if (this.socket !== null) {
      this.socket.close();
      this.socket = null;
    }
  }

  send(message: string): void {
    if (this.socket?.readyState === WebSocket.OPEN) {
      this.socket.send(message);
    }
  }
}

export const seasonWebSocketClient = new SeasonWebSocketClient();
