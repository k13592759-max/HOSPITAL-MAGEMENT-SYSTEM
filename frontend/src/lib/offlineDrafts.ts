import Dexie, { type Table } from 'dexie';

type EncryptedDraft = {
  id: string;
  ownerId: string;
  hospitalId: string;
  createdAt: string;
  iv: string;
  ciphertext: string;
};
type DeviceKey = { id: string; key: CryptoKey };
export type PatientDraft<T> = { id: string; createdAt: string; payload: T };

class SmartCareOfflineDB extends Dexie {
  drafts!: Table<EncryptedDraft, string>;
  keys!: Table<DeviceKey, string>;

  constructor() {
    super('smartcare-offline-drafts');
    this.version(1).stores({ drafts: 'id,[ownerId+hospitalId],createdAt', keys: 'id' });
  }
}

const database = new SmartCareOfflineDB();

async function deviceKey(ownerId: string, hospitalId: string): Promise<CryptoKey> {
  if (!globalThis.crypto?.subtle || !globalThis.crypto.randomUUID) throw new Error('Secure browser storage is unavailable. Use HTTPS or localhost.');
  const id = `${hospitalId}:${ownerId}`;
  const existing = await database.keys.get(id);
  if (existing) return existing.key;
  const existingDraft = await database.drafts.where('[ownerId+hospitalId]').equals([ownerId, hospitalId]).first();
  if (existingDraft) throw new Error('The local encryption key is missing. Drafts are locked and were not changed.');
  const key = await crypto.subtle.generateKey({ name: 'AES-GCM', length: 256 }, false, ['encrypt', 'decrypt']);
  await database.keys.put({ id, key });
  return key;
}

function encodeBase64(bytes: Uint8Array): string {
  let binary = '';
  for (const byte of bytes) binary += String.fromCharCode(byte);
  return btoa(binary);
}

function decodeBase64(value: string): Uint8Array {
  const binary = atob(value);
  return Uint8Array.from(binary, (character) => character.charCodeAt(0));
}

export async function savePatientDraft<T>(ownerId: string, hospitalId: string, payload: T): Promise<PatientDraft<T>> {
  const key = await deviceKey(ownerId, hospitalId);
  const iv = crypto.getRandomValues(new Uint8Array(12));
  const bytes = new TextEncoder().encode(JSON.stringify(payload));
  const encrypted = await crypto.subtle.encrypt({ name: 'AES-GCM', iv }, key, bytes);
  const draft: EncryptedDraft = { id: crypto.randomUUID(), ownerId, hospitalId, createdAt: new Date().toISOString(), iv: encodeBase64(iv), ciphertext: encodeBase64(new Uint8Array(encrypted)) };
  await database.drafts.put(draft);
  return { id: draft.id, createdAt: draft.createdAt, payload };
}

export async function listPatientDrafts<T>(ownerId: string, hospitalId: string): Promise<PatientDraft<T>[]> {
  const key = await deviceKey(ownerId, hospitalId);
  const stored = await database.drafts.where('[ownerId+hospitalId]').equals([ownerId, hospitalId]).sortBy('createdAt');
  const decrypted = await Promise.all(stored.reverse().map(async (draft) => {
    const clear = await crypto.subtle.decrypt({ name: 'AES-GCM', iv: decodeBase64(draft.iv) }, key, decodeBase64(draft.ciphertext));
    return { id: draft.id, createdAt: draft.createdAt, payload: JSON.parse(new TextDecoder().decode(clear)) as T };
  }));
  return decrypted;
}

export async function deletePatientDraft(id: string, ownerId: string, hospitalId: string): Promise<void> {
  const draft = await database.drafts.get(id);
  if (draft?.ownerId === ownerId && draft.hospitalId === hospitalId) await database.drafts.delete(id);
}
