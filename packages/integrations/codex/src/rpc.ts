import type { Readable, Writable } from 'node:stream';
import type { RpcMessage } from './normalize.ts';

export interface RpcHandlers {
  /** Notification from the server (no id). */
  onNotification?: (msg: RpcMessage) => void;
  /** Request from the server (has id + method); answer with respond()/respondError(). */
  onRequest?: (msg: RpcMessage & { id: number | string }) => void;
  onClose?: (err?: Error) => void;
}

interface Pending {
  resolve: (v: unknown) => void;
  reject: (e: Error) => void;
  timer: ReturnType<typeof setTimeout>;
}

export class RpcError extends Error {
  readonly code: number;
  constructor(code: number, message: string) {
    super(message);
    this.code = code;
  }
}

/**
 * JSON-RPC over newline-delimited JSON, as spoken by `codex app-server` on stdio (messages carry
 * no `"jsonrpc"` field on the wire; we accept it if present).
 */
export class JsonRpcConnection {
  readonly #out: Writable;
  readonly #handlers: RpcHandlers;
  readonly #pending = new Map<number, Pending>();
  #nextId = 1;
  #buffer = '';
  #closed = false;

  constructor(input: Readable, output: Writable, handlers: RpcHandlers = {}) {
    this.#out = output;
    this.#handlers = handlers;
    input.setEncoding('utf8');
    input.on('data', (chunk: string) => this.#onData(chunk));
    input.on('end', () => this.close());
    input.on('error', (err: Error) => this.close(err));
  }

  get closed(): boolean {
    return this.#closed;
  }

  request(method: string, params?: unknown, timeoutMs = 30_000): Promise<unknown> {
    if (this.#closed) return Promise.reject(new Error('connection closed'));
    const id = this.#nextId++;
    return new Promise((resolve, reject) => {
      const timer = setTimeout(() => {
        this.#pending.delete(id);
        reject(new Error(`${method} timed out`));
      }, timeoutMs);
      this.#pending.set(id, { resolve, reject, timer });
      this.#write({ id, method, params });
    });
  }

  notify(method: string, params?: unknown): void {
    this.#write(params === undefined ? { method } : { method, params });
  }

  respond(id: number | string, result: unknown): void {
    this.#write({ id, result });
  }

  respondError(id: number | string, code: number, message: string): void {
    this.#write({ id, error: { code, message } });
  }

  close(err?: Error): void {
    if (this.#closed) return;
    this.#closed = true;
    for (const p of this.#pending.values()) {
      clearTimeout(p.timer);
      p.reject(err ?? new Error('connection closed'));
    }
    this.#pending.clear();
    this.#handlers.onClose?.(err);
  }

  #write(msg: unknown): void {
    if (!this.#closed) this.#out.write(`${JSON.stringify(msg)}\n`);
  }

  #onData(chunk: string): void {
    this.#buffer += chunk;
    let nl: number;
    while ((nl = this.#buffer.indexOf('\n')) >= 0) {
      const line = this.#buffer.slice(0, nl).trim();
      this.#buffer = this.#buffer.slice(nl + 1);
      if (line) this.#onLine(line);
    }
  }

  #onLine(line: string): void {
    let msg: Record<string, unknown>;
    try {
      msg = JSON.parse(line) as Record<string, unknown>;
    } catch {
      return;
    }
    const id = msg.id as number | string | undefined;
    if (typeof msg.method === 'string') {
      if (id !== undefined && id !== null)
        this.#handlers.onRequest?.(msg as unknown as RpcMessage & { id: number | string });
      else this.#handlers.onNotification?.(msg as unknown as RpcMessage);
      return;
    }
    if (typeof id !== 'number') return;
    const p = this.#pending.get(id);
    if (!p) return;
    this.#pending.delete(id);
    clearTimeout(p.timer);
    const error = msg.error as { code?: number; message?: string } | undefined;
    if (error) p.reject(new RpcError(error.code ?? -1, error.message ?? 'rpc error'));
    else p.resolve(msg.result);
  }
}
