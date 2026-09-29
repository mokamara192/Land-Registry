export interface Transaction {
  get<T>(key: string): Promise<T | null>;
  put<T>(key: string, value: T): Promise<void>;
  list<T>(prefix: string): Promise<T[]>;
}
export interface Store {
  transaction<T>(operation: (transaction: Transaction) => Promise<T>): Promise<T>;
}
