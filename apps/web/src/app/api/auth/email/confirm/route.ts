import { publicJsonRoute } from "@/lib/auth-route";

export const POST = (request: Request) => publicJsonRoute("/auth/email/confirm", request);
