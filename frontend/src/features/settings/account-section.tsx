/** Settings → Account: change password, signed-in devices, sign out (requirements 7.8, 8). */

import { LogOut, Monitor, Smartphone } from "lucide-react";
import { useState } from "react";
import { useNavigate } from "react-router";

import { ApiError, errorMessage } from "@/api/http";
import { useChangePassword, useLogout, useMe, useRevokeSession, useSessions } from "@/api/queries";
import type { SessionInfo } from "@/api/types";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { FieldError, Input, Label } from "@/components/ui/input";
import { Card, ErrorNote, SectionLabel, Spinner } from "@/components/ui/misc";
import { formatRelative } from "@/lib/format";

const MIN_PASSWORD = 12;

export function AccountSection() {
  const me = useMe();
  const logout = useLogout();
  const navigate = useNavigate();
  const [passwordOpen, setPasswordOpen] = useState(false);
  const [changed, setChanged] = useState(false);

  return (
    <Card className="space-y-4 p-4">
      <SectionLabel>Account</SectionLabel>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-sm text-muted-foreground">Signed in as {me.data?.email}</p>
        <div className="flex gap-2">
          <Button variant="outline" size="sm" onClick={() => setPasswordOpen(true)}>
            Change password
          </Button>
          <Button
            variant="outline"
            size="sm"
            onClick={() => logout.mutate(undefined, { onSettled: () => navigate("/login", { replace: true }) })}
          >
            <LogOut /> Sign out
          </Button>
        </div>
      </div>
      {changed && <p className="text-sm text-primary">Password changed. Every other device has been signed out.</p>}
      <Devices />
      <PasswordDialog
        open={passwordOpen}
        onClose={() => setPasswordOpen(false)}
        onChanged={() => {
          setPasswordOpen(false);
          setChanged(true);
        }}
      />
    </Card>
  );
}

function deviceIcon(device: string) {
  return /iphone|android|mobile|ipad/i.test(device) ? <Smartphone className="size-5" /> : <Monitor className="size-5" />;
}

function Devices() {
  const sessions = useSessions();
  const revoke = useRevokeSession();
  const [pending, setPending] = useState<string | null>(null);
  const others = sessions.data?.filter((s) => !s.current) ?? [];

  const signOut = (s: SessionInfo) => {
    setPending(s.id);
    revoke.mutate(s.id, { onSettled: () => setPending(null) });
  };

  return (
    <div className="space-y-2 border-t pt-4">
      <div className="flex items-center justify-between gap-2">
        <p className="text-sm font-medium">Signed-in devices</p>
        {others.length > 1 && (
          <Button
            variant="ghost"
            size="sm"
            disabled={revoke.isPending}
            onClick={() => others.reduce((p, s) => p.then(() => revoke.mutateAsync(s.id)), Promise.resolve() as Promise<unknown>)}
          >
            Sign out all others
          </Button>
        )}
      </div>
      {sessions.isPending ? (
        <Spinner />
      ) : sessions.isError ? (
        <ErrorNote>{errorMessage(sessions.error)}</ErrorNote>
      ) : (
        <ul className="divide-y rounded-lg border">
          {sessions.data?.map((s) => (
            <li key={s.id} className="flex items-center gap-3 px-3 py-2.5">
              <span className="text-muted-foreground">{deviceIcon(s.device)}</span>
              <div className="min-w-0 flex-1">
                <p className="truncate text-sm">
                  {s.device}
                  {s.current && <span className="ml-2 rounded-full bg-primary-soft px-2 py-0.5 text-[11px] font-medium text-primary">This device</span>}
                </p>
                <p className="text-xs text-muted-foreground">
                  Active {formatRelative(s.last_seen_at)} · signed in {formatRelative(s.created_at)}
                </p>
              </div>
              {!s.current && (
                <Button variant="ghost" size="sm" disabled={pending === s.id} onClick={() => signOut(s)}>
                  {pending === s.id ? "…" : "Sign out"}
                </Button>
              )}
            </li>
          ))}
        </ul>
      )}
      {revoke.isError && <ErrorNote>{errorMessage(revoke.error)}</ErrorNote>}
    </div>
  );
}

function PasswordDialog({ open, onClose, onChanged }: { open: boolean; onClose: () => void; onChanged: () => void }) {
  const change = useChangePassword();
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [repeat, setRepeat] = useState("");
  const [local, setLocal] = useState<Record<string, string>>({});
  const server = change.error instanceof ApiError ? change.error.body.fields : {};
  const errors = { ...server, ...local };

  const reset = () => {
    setCurrent("");
    setNext("");
    setRepeat("");
    setLocal({});
    change.reset();
  };
  const close = () => {
    if (change.isPending) return;
    reset();
    onClose();
  };
  const submit = () => {
    const problems: Record<string, string> = {};
    if (!current) problems.current_password = "Enter your current password";
    if (next.length < MIN_PASSWORD) problems.new_password = `Use at least ${MIN_PASSWORD} characters`;
    else if (next !== repeat) problems.repeat = "The passwords don't match";
    setLocal(problems);
    if (Object.keys(problems).length) return;
    change.mutate(
      { current_password: current, new_password: next },
      {
        onSuccess: () => {
          reset();
          onChanged();
        },
      },
    );
  };

  return (
    <Dialog
      open={open}
      onClose={close}
      title="Change password"
      footer={
        <>
          <Button variant="ghost" onClick={close} disabled={change.isPending}>
            Cancel
          </Button>
          <Button onClick={submit} disabled={change.isPending}>
            {change.isPending ? "Saving…" : "Change password"}
          </Button>
        </>
      }
    >
      <form
        className="space-y-4"
        onSubmit={(e) => {
          e.preventDefault();
          submit();
        }}
      >
        <p className="text-sm text-muted-foreground">
          This is the shared password, so tell the other person. Every other device will be signed out.
        </p>
        <div className="space-y-1.5">
          <Label htmlFor="pw-current">Current password</Label>
          <Input id="pw-current" type="password" autoComplete="current-password" value={current} onChange={(e) => setCurrent(e.target.value)} />
          <FieldError message={errors.current_password} />
        </div>
        <div className="space-y-1.5">
          <Label htmlFor="pw-new">New password</Label>
          <Input id="pw-new" type="password" autoComplete="new-password" value={next} onChange={(e) => setNext(e.target.value)} />
          <FieldError message={errors.new_password} />
          {!errors.new_password && <p className="text-xs text-muted-foreground">At least {MIN_PASSWORD} characters. A short phrase works well.</p>}
        </div>
        <div className="space-y-1.5">
          <Label htmlFor="pw-repeat">Repeat new password</Label>
          <Input id="pw-repeat" type="password" autoComplete="new-password" value={repeat} onChange={(e) => setRepeat(e.target.value)} />
          <FieldError message={errors.repeat} />
        </div>
        {change.isError && !Object.keys(server).length && <ErrorNote>{errorMessage(change.error)}</ErrorNote>}
        <button type="submit" hidden />
      </form>
    </Dialog>
  );
}
