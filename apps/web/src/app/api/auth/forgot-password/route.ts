import { publicJsonRoute } from "@/lib/auth-route";

export const POST = (request: Request) => publicJsonRoute("/auth/forgot-password", request);
