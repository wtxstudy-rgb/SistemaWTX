import { ArrowLeft } from "lucide-react";
import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import { LEGAL } from "../legal";
import Logo from "./Logo";

export function LegalLayout({ title, intro, children }: { title: string; intro: string; children: ReactNode }) {
  return (
    <div className="min-h-full px-5 py-10">
      <div className="mx-auto w-full max-w-3xl">
        <div className="flex items-center justify-between gap-4">
          <Logo />
          <Link to="/login" className="inline-flex items-center gap-1.5 text-sm text-wtx-blue-text hover:underline">
            <ArrowLeft size={15} /> Voltar
          </Link>
        </div>
        <h1 className="mt-8 text-2xl font-semibold tracking-tight sm:text-3xl">{title}</h1>
        <p className="mt-2 text-xs text-wtx-muted">
          Versão {LEGAL.versao} · atualizada em {LEGAL.atualizadoEm}
        </p>
        <p className="mt-5 text-sm leading-relaxed text-wtx-muted">{intro}</p>
        <div className="mt-6 space-y-7 text-sm leading-relaxed">{children}</div>
        <footer className="mt-12 border-t border-white/10 pt-5 text-xs text-wtx-muted">
          <nav className="flex flex-wrap gap-x-5 gap-y-1">
            <Link to="/termos" className="hover:text-white">Termos de Uso</Link>
            <Link to="/privacidade" className="hover:text-white">Política de Privacidade</Link>
          </nav>
          <p className="mt-2">
            © {new Date().getFullYear()} {LEGAL.razaoSocial || LEGAL.produto}
            {LEGAL.cnpj ? ` · CNPJ ${LEGAL.cnpj}` : ""}
          </p>
        </footer>
      </div>
    </div>
  );
}

export function Section({ n, title, children }: { n: number; title: string; children: ReactNode }) {
  return (
    <section id={`s${n}`}>
      <h2 className="text-base font-semibold">
        {n}. {title}
      </h2>
      <div className="mt-2 space-y-2 text-wtx-muted [&_strong]:text-white [&_ul]:list-disc [&_ul]:space-y-1 [&_ul]:pl-5">{children}</div>
    </section>
  );
}
