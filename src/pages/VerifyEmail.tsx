import { useEffect, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { CheckCircle2, Loader2, XCircle } from "lucide-react";
import { Button } from "@/components/ui/button";
import { verifyEmail } from "@/lib/api";

type Status = "pending" | "success" | "error";

export default function VerifyEmail() {
  const { key } = useParams<{ key: string }>();
  const [status, setStatus] = useState<Status>("pending");
  const [message, setMessage] = useState("");
  // StrictMode monta o efeito duas vezes; a chave só pode ser confirmada uma vez.
  const started = useRef(false);

  useEffect(() => {
    if (started.current) return;
    started.current = true;
    if (!key) {
      setStatus("error");
      setMessage("Link de verificação inválido.");
      return;
    }
    verifyEmail(key)
      .then(() => setStatus("success"))
      .catch((err: unknown) => {
        setStatus("error");
        setMessage(err instanceof Error ? err.message : "Link inválido ou expirado.");
      });
  }, [key]);

  return (
    <div className="min-h-screen bg-slate-50 flex items-center justify-center p-4">
      <div className="w-full max-w-sm bg-white rounded-2xl shadow-sm border border-slate-200 p-6 text-center space-y-4">
        {status === "pending" && (
          <>
            <Loader2 className="h-10 w-10 mx-auto animate-spin text-sky-600" />
            <p className="text-slate-700">Verificando seu e-mail...</p>
          </>
        )}
        {status === "success" && (
          <>
            <CheckCircle2 className="h-10 w-10 mx-auto text-green-600" />
            <p className="text-slate-700">E-mail verificado. Você já pode entrar.</p>
          </>
        )}
        {status === "error" && (
          <>
            <XCircle className="h-10 w-10 mx-auto text-red-600" />
            <p className="text-slate-700">{message || "Link inválido ou expirado."}</p>
            <p className="text-sm text-slate-500">Na tela de login você pode pedir um novo link.</p>
          </>
        )}
        {status !== "pending" && (
          <Button asChild className="w-full bg-sky-600 hover:bg-sky-700 text-white">
            <Link to="/login">Ir para o login</Link>
          </Button>
        )}
      </div>
    </div>
  );
}
