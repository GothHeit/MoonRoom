import { fireEvent, render } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { Avatar } from "./Avatar";

const upload = { kind: "upload", preset: null, version: 1, url: null } as const;

describe("Avatar", () => {
  it("shows the picture", () => {
    const { container } = render(<Avatar userId="u1" username="kafka" avatar={upload} />);
    expect(container.querySelector("img")).not.toBeNull();
  });

  it("falls back to the initial when the picture fails to load", () => {
    const { container } = render(<Avatar userId="u1" username="kafka" avatar={upload} />);
    fireEvent.error(container.querySelector("img")!);
    expect(container.querySelector("img")).toBeNull();
    expect(container.textContent).toBe("k");
  });
});
