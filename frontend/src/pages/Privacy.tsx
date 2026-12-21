import { Link } from "react-router-dom";
import { LegalLayout, Section } from "../components/LegalLayout";
import { contatoPrivacidade, LEGAL } from "../legal";

export default function Privacy() {
  const contato = contatoPrivacidade();
  return (
    <LegalLayout
      title="Política de Privacidade"
      intro={`Explicamos aqui quais dados pessoais o ${LEGAL.produto} trata, para quê, com quem compartilha e quais são os seus direitos, conforme a Lei Geral de Proteção de Dados (LGPD, Lei 13.709/2018).`}
    >
      <Section n={1} title="Quem é o responsável">
        <p>
          Pelos dados da sua <strong>conta</strong> (login, e-mail, cobrança), o controlador é {LEGAL.razaoSocial || `a empresa responsável pelo ${LEGAL.produto}`}
          {LEGAL.cnpj ? `, CNPJ ${LEGAL.cnpj}` : ""}
          {LEGAL.endereco ? `, ${LEGAL.endereco}` : ""}.
        </p>
        <p>
          Pelos dados dos <strong>clientes e leads que a sua empresa cadastra</strong> no CRM, no chat ou no site, o controlador é a sua empresa; a WTX age como operadora, tratando esses dados só para prestar o serviço e conforme as suas instruções.
        </p>
        {LEGAL.encarregadoNome || LEGAL.encarregadoEmail ? (
          <p>
            Encarregado de dados (DPO): {LEGAL.encarregadoNome}
            {LEGAL.encarregadoEmail ? ` — ${LEGAL.encarregadoEmail}` : ""}.
          </p>
        ) : null}
      </Section>
      <Section n={2} title="Dados que tratamos">
        <ul>
          <li><strong>Conta:</strong> nome, e-mail, senha (guardada apenas em formato criptografado, nunca em texto), cargo/permissão, nome da empresa. No login com Google recebemos nome, e-mail e identificador da conta Google; não temos acesso à sua senha do Google.</li>
          <li><strong>Conteúdo da empresa:</strong> contatos (nome, e-mail, telefone, origem, anotações), interações, tarefas, agendamentos, base de conhecimento, conversas com a IA e site publicado.</li>
          <li><strong>Pagamento:</strong> plano, status e identificadores da transação. Os dados do cartão são tratados pelo Mercado Pago e não passam pelos nossos servidores.</li>
          <li><strong>Uso e segurança:</strong> registros de acesso e de ações (data, usuário, IP e navegador), consumo de tokens e eventos de segurança.</li>
          <li><strong>Cookies:</strong> usamos apenas um cookie essencial de sessão (<code>wtx_rt</code>, HttpOnly) para manter você conectado. Não usamos cookies de publicidade.</li>
        </ul>
      </Section>
      <Section n={3} title="Para que usamos (e a base legal)">
        <ul>
          <li>Criar e manter a sua conta e prestar o serviço contratado — <em>execução de contrato</em>.</li>
          <li>Cobrar, emitir comprovantes e cumprir obrigações fiscais — <em>contrato e obrigação legal</em>.</li>
          <li>Proteger o sistema contra fraude e abuso, e manter registros de segurança — <em>legítimo interesse</em>.</li>
          <li>Enviar e-mails de confirmação, recuperação de senha e avisos do serviço — <em>execução de contrato</em>.</li>
          <li>Melhorar o produto com dados agregados — <em>legítimo interesse</em>.</li>
        </ul>
        <p>Não vendemos dados pessoais.</p>
      </Section>
      <Section n={4} title="Com quem compartilhamos">
        <p>Usamos fornecedores que tratam dados em nosso nome, apenas no necessário:</p>
        <ul>
          <li><strong>Hospedagem e banco de dados:</strong> Render e Neon (infraestrutura em nuvem).</li>
          <li><strong>Inteligência artificial:</strong> provedores de IA (como Anthropic, OpenAI, Google Gemini e OpenRouter, conforme o modelo escolhido). As mensagens enviadas à IA e o contexto necessário (por exemplo, trechos da base de conhecimento) vão para o provedor para gerar a resposta. Também podem ser usados serviços de embeddings para busca na base de conhecimento.</li>
          <li><strong>Pagamentos:</strong> Mercado Pago.</li>
          <li><strong>E-mail transacional:</strong> serviço de envio de e-mail (SMTP/Brevo).</li>
          <li><strong>Login com Google:</strong> Google, apenas se você escolher entrar por ele.</li>
        </ul>
        <p>
          Também podemos compartilhar dados por ordem judicial ou exigência legal. Alguns desses fornecedores ficam fora do Brasil; nesses casos a transferência internacional ocorre com as garantias previstas na LGPD (art. 33).
        </p>
      </Section>
      <Section n={5} title="Por quanto tempo guardamos">
        <ul>
          <li>Dados da conta e da empresa: enquanto a conta estiver ativa.</li>
          <li>Ao excluir a conta, seus dados pessoais são anonimizados e suas conversas com a IA são apagadas. Se você era a única pessoa da empresa, os dados da empresa (contatos, agenda, conhecimento, site) também são apagados e a assinatura paga é cancelada.</li>
          <li>Guardamos apenas o que a lei exige ou permite: registros de acesso e de ações (com data e IP), e o extrato financeiro de tokens e cobranças, sem os seus dados de cadastro, pelo prazo legal.</li>
          <li>Backups e registros de segurança são mantidos por período limitado e depois descartados.</li>
        </ul>
      </Section>
      <Section n={6} title="Seus direitos">
        <p>
          Dentro do sistema, em <strong>Configurações &gt; Privacidade e dados</strong>, você mesmo pode baixar seus dados, baixar os dados da empresa (administradores) e excluir sua conta, sem precisar pedir a ninguém.
        </p>
        <p>Você pode pedir, a qualquer momento: confirmação de que tratamos seus dados; acesso; correção; anonimização, bloqueio ou eliminação de dados desnecessários; portabilidade; informação sobre com quem compartilhamos; revogação de consentimento; e revisão de decisões automatizadas.</p>
        {contato ? (
          <p>
            Envie o pedido para <a href={`mailto:${contato}`} className="text-wtx-blue-text hover:underline">{contato}</a>. Respondemos no prazo legal. Você também pode reclamar à Autoridade Nacional de Proteção de Dados (ANPD).
          </p>
        ) : (
          <p>Você também pode reclamar à Autoridade Nacional de Proteção de Dados (ANPD).</p>
        )}
        <p>
          Se você é cliente ou lead de uma empresa que usa o {LEGAL.produto}, peça diretamente a essa empresa (a controladora dos seus dados); nós ajudamos a atendê-la.
        </p>
      </Section>
      <Section n={7} title="Segurança">
        <p>
          Adotamos medidas como conexão criptografada (HTTPS), senhas com hash forte, separação dos dados entre empresas, controle de permissões, limites contra tentativas de abuso, confirmação de e-mail e registro de ações. Nenhum sistema é 100% seguro; se houver incidente que possa causar risco relevante, avisaremos os afetados e a ANPD, como a lei exige.
        </p>
      </Section>
      <Section n={8} title="Crianças e adolescentes">
        <p>O serviço é voltado a empresas e maiores de 18 anos. Não coletamos dados de crianças de forma intencional.</p>
      </Section>
      <Section n={9} title="Mudanças nesta política">
        <p>
          Podemos atualizar esta política. A versão atual e a data aparecem no topo da página, e mudanças relevantes serão comunicadas. Veja também os <Link to="/termos" className="text-wtx-blue-text hover:underline">Termos de Uso</Link>.
        </p>
      </Section>
    </LegalLayout>
  );
}
