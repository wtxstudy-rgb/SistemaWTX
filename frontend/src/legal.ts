// Dados da empresa usados nos Termos de Uso e na Política de Privacidade.
// PREENCHA antes de divulgar o sistema: campos vazios simplesmente não aparecem nas páginas.
// Estas informações são públicas (aparecem no site), então não coloque nada sigiloso aqui.
export const LEGAL = {
  produto: "WTX Intelligence",
  // Razão social e CNPJ de quem opera o serviço (ex.: "WTX Digital Ltda." / "00.000.000/0001-00").
  razaoSocial: "",
  cnpj: "",
  endereco: "",
  // E-mail para dúvidas e para o titular exercer direitos (LGPD). Ex.: privacidade@seudominio.com.br
  emailContato: "",
  // Nome e e-mail do encarregado de dados (DPO). Se vazio, o e-mail de contato atende essa função.
  encarregadoNome: "",
  encarregadoEmail: "",
  // Cidade/UF do foro. Ex.: "São Paulo/SP"
  foro: "",
  // Quando o texto mudar de forma relevante, atualize a data e a versão.
  versao: "1.0",
  atualizadoEm: "17 de dezembro de 2026",
} as const;

export const contatoPrivacidade = (): string => LEGAL.encarregadoEmail || LEGAL.emailContato;
