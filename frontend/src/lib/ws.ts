"use client";

import { useEffect, useRef, useState } from "react";
import { getToken, WS_BASE } from "./api";

export interface LiveEvent {
  type: string;
  data: Record<string, unknown>;
  receivedAt: string;
}

export function useLiveSocket(onEvent?: (ev: LiveEvent) => void) {
  const [connected, setConnected] = useState(false);
  const [events, setEvents] = useState<LiveEvent[]>([]);
  const callbackRef = useRef(onEvent);

  useEffect(() => {
    callbackRef.current = onEvent;
  }, [onEvent]);

  useEffect(() => {
    const token = getToken();
    if (!token) return;

    let ws: WebSocket | null = null;
    let reconnectTimer: ReturnType<typeof setTimeout> | null = null;
    let closedByUser = false;

    const connect = () => {
      try {
        ws = new WebSocket(`${WS_BASE}/ws/live?token=${encodeURIComponent(token)}`);
        ws.onopen = () => setConnected(true);
        ws.onclose = () => {
          setConnected(false);
          if (!closedByUser) {
            reconnectTimer = setTimeout(connect, 3000);
          }
        };
        ws.onerror = () => {
          ws?.close();
        };
        ws.onmessage = (msg) => {
          try {
            const parsed = JSON.parse(msg.data);
            if (parsed.type === "connected") return;
            const ev: LiveEvent = {
              type: parsed.type,
              data: parsed.data || {},
              receivedAt: new Date().toISOString(),
            };
            setEvents((prev) => [ev, ...prev].slice(0, 40));
            callbackRef.current?.(ev);
          } catch {
            // ignore malformed frame
          }
        };
      } catch {
        setConnected(false);
      }
    };

    connect();
    return () => {
      closedByUser = true;
      if (reconnectTimer) clearTimeout(reconnectTimer);
      ws?.close();
    };
  }, []);

  return { connected, events };
}
