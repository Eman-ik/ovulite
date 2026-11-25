import { useEffect, useState } from "react";
import api from "@/lib/api";

/** Whether outsiders may make accounts (DEC-150); closed until the server says otherwise. */
export function useSignupOpen(): { open: boolean; known: boolean; passwordReset: boolean } {
  const [state, setState] = useState({ open: false, known: false, passwordReset: false });
  useEffect(() => {
    let stale = false;
    api.get<{ signup: boolean; password_reset?: boolean }>("/public/options")
      .then(({ data }) => { if (!stale) setState({ open: data.signup === true, known: true, passwordReset: data.password_reset === true }); })
      .catch(() => { if (!stale) setState({ open: false, known: true, passwordReset: false }); });
    return () => { stale = true; };
  }, []);
  return state;
}

/** Where an outsider writes to the programme. */
export const ASK_PATH = "/results#ask";
