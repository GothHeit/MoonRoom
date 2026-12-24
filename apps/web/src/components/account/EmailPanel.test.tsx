import { fireEvent, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { renderAccount } from "@/test/account-intl";

import { EmailPanel } from "./EmailPanel";

const refresh = vi.fn();
vi.mock("@/i18n/navigation", () => ({ useRouter: () => ({ replace: vi.fn(), refresh }) }));
const client = vi.hoisted(() => ({ GET: vi.fn(), PUT: vi.fn(), POST: vi.fn(), DELETE: vi.fn(), PATCH: vi.fn() }));
vi.mock("@/lib/api", () => ({ api: client }));

afterEach(() => {
  for (const fn of Object.values(client)) fn.mockReset();
  refresh.mockClear();
});

describe("EmailPanel", () => {
  it("adds an email with the password", async () => {
    client.PUT.mockResolvedValue({ response: { ok: true } });
    renderAccount(<EmailPanel email={null} confirmed={false} />);
    fireEvent.click(screen.getByRole("button", { name: "Add email" }));
    fireEvent.change(screen.getByLabelText("Email"), { target: { value: "lara@example.com" } });
    fireEvent.change(screen.getByLabelText("Your password"), { target: { value: "password123" } });
    fireEvent.click(screen.getByRole("button", { name: "Send confirmation link" }));
    await waitFor(() => expect(refresh).toHaveBeenCalled());
    expect(client.PUT).toHaveBeenCalledWith("/me/email", { body: { email: "lara@example.com", password: "password123" } });
  });

  it("shows a pending address with resend, and a confirmed one without", () => {
    const { unmount } = renderAccount(<EmailPanel email="lara@example.com" confirmed={false} />);
    expect(screen.getByText("Waiting for confirmation")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Send again" })).toBeInTheDocument();
    unmount();
    renderAccount(<EmailPanel email="lara@example.com" confirmed />);
    expect(screen.getByText("✓ Confirmed")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Send again" })).toBeNull();
  });

  it("explains a wrong password", async () => {
    client.PUT.mockResolvedValue({ error: { error: { code: "wrong_password", message: "x" } }, response: { ok: false } });
    renderAccount(<EmailPanel email={null} confirmed={false} />);
    fireEvent.click(screen.getByRole("button", { name: "Add email" }));
    fireEvent.change(screen.getByLabelText("Email"), { target: { value: "a@b.co" } });
    fireEvent.change(screen.getByLabelText("Your password"), { target: { value: "x" } });
    fireEvent.click(screen.getByRole("button", { name: "Send confirmation link" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("The current password is wrong.");
  });
});
