import { type NextRequest, NextResponse } from "next/server";

/** Spares signed-out visitors a flash of the empty app. This is a convenience, not security:
 *  every API call is authorised by the backend. */
export function proxy(request: NextRequest) {
  if (request.cookies.has("supplyflow_session")) return NextResponse.next();
  const login = new URL("/login", request.url);
  const target = request.nextUrl.pathname + request.nextUrl.search;
  if (target !== "/") login.searchParams.set("next", target);
  return NextResponse.redirect(login);
}

export const config = { matcher: ["/((?!api|_next|login|icon.svg|favicon.ico).*)"] };
