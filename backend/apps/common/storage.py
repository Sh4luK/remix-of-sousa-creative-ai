from django.core.files.storage import storages


def public_storage():
    """Storage de arquivos públicos (imagem de produto, logo da marca).

    Callable para o model não congelar a instância na migração: em dev/test é o
    disco (MEDIA_ROOT); com R2 configurado, o bucket público servido por domínio próprio.
    Gerações usam o storage "default" (privado) e só saem pela view autenticada.
    """
    return storages["public"]
