import { Link } from "react-router-dom";
import { LegalLayout, Section } from "../components/LegalLayout";
import { contatoPrivacidade, LEGAL } from "../legal";

export default function Terms() {
  const contato = contatoPrivacidade();
  return (
    <LegalLayout
      title="Termos de Uso"
      intro={`Estes termos regulam o uso do ${LEGAL.produto}. Ao criar uma conta ou entrar no sistema, você declara que leu e concorda com eles. Se não concordar, não use o serviço.`}
    >
      <Section n={1} title="O que é o serviço">
        <p>
          O {LEGAL.produto} é uma plataforma online para empresas, com CRM (contatos e funil de vendas), agenda, assistente e agentes de inteligência artificial, criação de site e cobrança por assinatura.
          {LEGAL.razaoSocial ? ` É oferecido por ${LEGAL.razaoSocial}${LEGAL.cnpj ? `, CNPJ ${LEGAL.cnpj}` : ""}.` : ""}
        </p>
      </Section>
      <Section n={2} title="Conta e responsabilidades">
        <ul>
          <li>Você deve ter capacidade legal para contratar e informar dados verdadeiros e atualizados.</li>
          <li>Confirme seu e-mail: alguns recursos (como a IA e o convite de usuários) só são liberados depois disso.</li>
          <li>Você é responsável por guardar sua senha e por tudo que for feito na sua conta. Avise-nos se suspeitar de acesso indevido.</li>
          <li>Ao convidar outras pessoas para a sua empresa, você responde por elas e pelas permissões que der.</li>
        </ul>
      </Section>
      <Section n={3} title="Uso aceitável">
        <p>É proibido usar o serviço para:</p>
        <ul>
          <li>violar a lei, direitos de terceiros ou a privacidade de outras pessoas, inclusive enviar mensagens em massa sem base legal (spam);</li>
          <li>publicar conteúdo ilegal, ofensivo, fraudulento ou que engane pessoas;</li>
          <li>tentar acessar dados de outras empresas, contornar limites, testar vulnerabilidades sem autorização ou sobrecarregar o sistema;</li>
          <li>copiar, revender ou fazer engenharia reversa do serviço, salvo o que a lei permitir.</li>
        </ul>
        <p>Podemos suspender ou encerrar contas que descumpram estas regras, avisando quando possível.</p>
      </Section>
      <Section n={4} title="Seus dados e os dados dos seus clientes">
        <p>
          O conteúdo que você coloca no sistema (contatos, anotações, mensagens, arquivos, site) continua sendo seu. Você nos autoriza a tratá-lo apenas para prestar o serviço.
        </p>
        <p>
          Em relação aos dados pessoais dos seus clientes e leads, <strong>você é o controlador</strong> e a WTX atua como <strong>operadora</strong>, seguindo suas instruções. Cabe a você ter base legal para coletá-los e informar essas pessoas. Veja detalhes na <Link to="/privacidade" className="text-wtx-blue-text hover:underline">Política de Privacidade</Link>.
        </p>
      </Section>
      <Section n={5} title="Inteligência artificial">
        <ul>
          <li>As respostas da IA são geradas automaticamente e <strong>podem conter erros</strong>. Revise antes de enviar a clientes ou tomar decisões importantes.</li>
          <li>O que você escreve para a IA, e o contexto necessário para responder, é enviado ao provedor de IA configurado. Não inclua dados sensíveis sem necessidade.</li>
          <li>Você é responsável pelo uso que fizer do conteúdo gerado.</li>
        </ul>
      </Section>
      <Section n={6} title="Planos, tokens e pagamento">
        <ul>
          <li>O serviço é oferecido em planos, com período de teste (hoje, 14 dias) e limites de usuários, contatos, armazenamento e uso de IA, conforme a página de Planos.</li>
          <li>O uso de IA consome <strong>tokens</strong> da carteira da empresa. Ao esgotar o saldo, a IA é bloqueada até a renovação ou a compra de pacote extra.</li>
          <li>Os pagamentos são processados pelo Mercado Pago. Não armazenamos os dados completos do seu cartão.</li>
          <li>Valores e condições podem mudar; alterações de preço valem para os ciclos seguintes, com aviso prévio razoável.</li>
          <li>Você pode cancelar quando quiser; o acesso segue até o fim do período já pago. Seus direitos de consumidor, inclusive o de arrependimento em até 7 dias nas contratações à distância, ficam preservados.</li>
        </ul>
      </Section>
      <Section n={7} title="Disponibilidade e backups">
        <p>
          Trabalhamos para manter o serviço no ar, mas não garantimos funcionamento ininterrupto: pode haver manutenção, instabilidade de terceiros (hospedagem, provedores de IA, e-mail) ou casos fora do nosso controle. Faça exportações dos dados que considerar críticos.
        </p>
      </Section>
      <Section n={8} title="Propriedade intelectual">
        <p>
          O software, a marca e o design do {LEGAL.produto} pertencem à empresa responsável pelo serviço. Estes termos não transferem nenhum desses direitos; você recebe apenas uma licença limitada, pessoal e revogável de uso enquanto a conta estiver ativa.
        </p>
      </Section>
      <Section n={9} title="Limitação de responsabilidade">
        <p>
          Na extensão permitida pela lei, não respondemos por lucros cessantes, perda de oportunidades ou danos indiretos, nem por decisões tomadas com base em conteúdo gerado por IA. Nada aqui limita responsabilidades que a lei não permita limitar, como as previstas no Código de Defesa do Consumidor.
        </p>
      </Section>
      <Section n={10} title="Encerramento">
        <p>
          Você pode parar de usar o serviço e pedir a exclusão da conta a qualquer momento. Também podemos encerrar o serviço ou a sua conta nos casos de violação destes termos, falta de pagamento ou exigência legal. Após o encerramento, os dados são tratados conforme a Política de Privacidade.
        </p>
      </Section>
      <Section n={11} title="Mudanças nestes termos">
        <p>
          Podemos atualizar estes termos. Quando a mudança for relevante, avisaremos pelo sistema ou por e-mail. Continuar usando o serviço depois do aviso significa que você aceita a nova versão.
        </p>
      </Section>
      <Section n={12} title="Lei aplicável e contato">
        <p>
          Estes termos seguem as leis do Brasil.{LEGAL.foro ? ` Fica eleito o foro de ${LEGAL.foro}, ressalvado o foro do domicílio do consumidor quando a lei o garantir.` : ""}
          {contato ? (
            <>
              {" "}Dúvidas: <a href={`mailto:${contato}`} className="text-wtx-blue-text hover:underline">{contato}</a>.
            </>
          ) : null}
        </p>
      </Section>
    </LegalLayout>
  );
}
