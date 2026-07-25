export class LruCache<K, V> {
  private readonly values = new Map<K, V>();

  constructor(private limit: number) {
    this.limit = Math.max(1, Math.floor(limit));
  }

  get(key: K): V | undefined {
    const value = this.values.get(key);
    if (value === undefined) {
      return undefined;
    }
    this.values.delete(key);
    this.values.set(key, value);
    return value;
  }

  set(key: K, value: V): void {
    this.values.delete(key);
    this.values.set(key, value);
    while (this.values.size > this.limit) {
      const oldest = this.values.keys().next().value as K | undefined;
      if (oldest === undefined) {
        break;
      }
      this.values.delete(oldest);
    }
  }

  resize(limit: number): void {
    this.limit = Math.max(1, Math.floor(limit));
    while (this.values.size > this.limit) {
      const oldest = this.values.keys().next().value as K | undefined;
      if (oldest === undefined) {
        break;
      }
      this.values.delete(oldest);
    }
  }

  clear(): void {
    this.values.clear();
  }

  get size(): number {
    return this.values.size;
  }
}
