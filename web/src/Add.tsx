import { useRef, useState, type ChangeEvent, type FormEvent } from "react";
import { api, type Save } from "./api";
import { Icon, Menu, message, type IconName } from "./ui";

const FILES: { label: string; hint: string; icon: IconName; accept: string }[] = [
  { label: "PDF", hint: "Up to 10 MB", icon: "file", accept: "application/pdf" },
  { label: "Screenshot", hint: "PNG, JPEG or WebP", icon: "image", accept: "image/png,image/jpeg,image/webp" },
];

export function Add({ onAdded }: { onAdded: () => Promise<void> }) {
  const form = useRef<HTMLFormElement>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const send = async (request: () => Promise<Save>, close: () => void) => {
    setBusy(true);
    setError("");
    try {
      await request();
      close();
      await onAdded();
    } catch (err) {
      setError(message(err));
    } finally {
      setBusy(false);
    }
  };
  const submit = (e: FormEvent<HTMLFormElement>, close: () => void) => {
    e.preventDefault();
    const url = String(new FormData(e.currentTarget).get("url")).trim();
    void send(() => api.add(url), close);
  };
  const upload = (e: ChangeEvent<HTMLInputElement>, close: () => void) => {
    const file = e.currentTarget.files?.[0];
    e.currentTarget.value = "";
    if (file) void send(() => api.upload(file), close);
  };

  return (
    <Menu icon="plus" label="Save something" onClose={() => { form.current?.reset(); setError(""); }}>
      {(close) => (
        <form ref={form} onSubmit={(e) => submit(e, close)}>
          <div className="link-field">
            <input name="url" type="url" placeholder="Paste a link" aria-label="Link to save" required />
            <button className="main-button" disabled={busy}>{busy ? "Saving…" : "Save"}</button>
          </div>
          {error && <p role="alert" className="error">{error}</p>}
          {FILES.map((f) => (
            <label key={f.label} className="menu-item">
              <span className="menu-icon"><Icon of={f.icon} /></span>
              <span>{f.label}<small>{f.hint}</small></span>
              <input type="file" accept={f.accept} disabled={busy} onChange={(e) => upload(e, close)} />
            </label>
          ))}
        </form>
      )}
    </Menu>
  );
}
