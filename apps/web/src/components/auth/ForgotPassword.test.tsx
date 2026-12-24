import { fireEvent, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { renderIntl } from "@/test/intl";

import { ConfirmEmail } from "./ConfirmEmail";
import { ForgotPasswordForm } from "./ForgotPasswordForm";
import { LoginForm } from "./LoginForm";

vi.mock("@/i18n/navigation", () => ({
  useRouter: () => ({ replace: vi.fn(), refresh: vi.fn() }),
  Link: ({ children, href }: { children: React.ReactNode; href: string }) => <a href={href}>{children}</a>,
}));

afterEach(() => vi.unstubAllGlobals());

describe("ForgotPasswordForm", () => {
  it("sends the email and shows the same wording whatever the address", async () => {
    const fetchMock = vi.fn<(url: string, init?: RequestInit) => Promise<Response>>(async () => new Response(null, { status: 204 }));
    vi.stubGlobal("fetch", fetchMock);
    renderIntl(<ForgotPasswordForm />);
    fireEvent.change(screen.getByLabelText("Email"), { target: { value: "lara@example.com" } });
    fireEvent.click(screen.getByRole("button", { name: "Send reset link" }));
    expect(await screen.findByText("Check your email")).toBeInTheDocument();
    expect(screen.getByText(/If that email belongs to an account/)).toBeInTheDocument();
    expect(JSON.parse(String(fetchMock.mock.calls[0]?.[1]?.body))).toEqual({ email: "lara@example.com" });
  });

  it("explains a rate limit", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => Response.json({ error: { code: "rate_limited", message: "x" } }, { status: 429 })));
    renderIntl(<ForgotPasswordForm />);
    fireEvent.change(screen.getByLabelText("Email"), { target: { value: "a@b.co" } });
    fireEvent.click(screen.getByRole("button", { name: "Send reset link" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Too many attempts");
  });
});

describe("LoginForm forgot link", () => {
  it("shows the link only when email recovery is on", () => {
    const { unmount } = renderIntl(<LoginForm emailRecovery />);
    expect(screen.getByRole("link", { name: "Forgot your password?" })).toHaveAttribute("href", "/forgot-password");
    unmount();
    renderIntl(<LoginForm />);
    expect(screen.queryByRole("link", { name: "Forgot your password?" })).toBeNull();
  });
});

describe("ConfirmEmail", () => {
  it("confirms with the token from the fragment and clears the address", async () => {
    window.history.replaceState(null, "", "/en/confirm-email#tok");
    const fetchMock = vi.fn<(url: string, init?: RequestInit) => Promise<Response>>(async () => new Response(null, { status: 204 }));
    vi.stubGlobal("fetch", fetchMock);
    renderIntl(<ConfirmEmail />);
    expect(await screen.findByText("Email confirmed")).toBeInTheDocument();
    expect(JSON.parse(String(fetchMock.mock.calls[0]?.[1]?.body))).toEqual({ token: "tok" });
    expect(window.location.hash).toBe("");
  });

  it("says when the address is taken or the link is dead", async () => {
    window.history.replaceState(null, "", "/en/confirm-email#tok");
    vi.stubGlobal("fetch", vi.fn(async () => Response.json({ error: { code: "email_taken", message: "x" } }, { status: 409 })));
    const { unmount } = renderIntl(<ConfirmEmail />);
    expect(await screen.findByText("Already in use")).toBeInTheDocument();
    unmount();
    window.history.replaceState(null, "", "/en/confirm-email");
    renderIntl(<ConfirmEmail />);
    expect(await screen.findByText("This link doesn't work")).toBeInTheDocument();
  });
});
