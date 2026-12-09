import ReactMarkdown from "react-markdown";

/** Renderiza Markdown vindo da IA. HTML cru é ignorado (react-markdown não o interpreta) e links abrem fora da página. */
export default function Markdown({ children }: { children: string }) {
  return (
    <div className="md">
      <ReactMarkdown
        components={{
          a: ({ href, children: c }) => (
            <a href={href} target="_blank" rel="noopener noreferrer nofollow" className="text-wtx-blue-text underline underline-offset-2">
              {c}
            </a>
          ),
        }}
      >
        {children}
      </ReactMarkdown>
    </div>
  );
}
