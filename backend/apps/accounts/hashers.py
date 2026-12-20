from django.contrib.auth.hashers import Argon2PasswordHasher


class WTXArgon2PasswordHasher(Argon2PasswordHasher):
    """Argon2id com os parâmetros mínimos recomendados pela OWASP (19 MiB, 2 passadas, 1 thread).

    O padrão do Django usa 100 MiB e 8 threads, o que numa instância pequena (Render grátis, ~0,1 CPU e 512 MB) deixa login e
    cadastro lentos e arrisca estourar a memória com poucos logins simultâneos. Os hashes já gravados continuam válidos
    (os parâmetros ficam dentro do hash) e são regravados com estes parâmetros no próximo login de cada usuário.
    """

    time_cost = 2
    memory_cost = 19456
    parallelism = 1
