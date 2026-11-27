import { useState, useEffect, useRef } from "haunted";
import type { Toast, ToastTone } from "../components/status-toast/status-toast.js";

const TOAST_TIMEOUT_MS = 10_000;

// Only a success hides itself: an error stays until dismissed, so it can be read.
export function useToast() {
  const [toast, setToast] = useState<Toast | null>(null);
  const timer = useRef<number | null>(null);

  const clearTimer = () => {
    if (timer.current === null) return;
    window.clearTimeout(timer.current);
    timer.current = null;
  };

  useEffect(() => clearTimer, []);

  const dismissToast = () => {
    clearTimer();
    setToast(null);
  };

  const show = (message: string, tone: ToastTone) => {
    clearTimer();
    setToast({ message, tone });
    if (tone !== "success") return;
    timer.current = window.setTimeout(() => {
      setToast(null);
      timer.current = null;
    }, TOAST_TIMEOUT_MS);
  };

  const showSuccess = (message: string) => show(message, "success");
  const showError = (message: string) => show(message, "error");

  return { toast, showSuccess, showError, dismissToast };
}
