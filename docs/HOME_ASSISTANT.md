# Pendências do KinKudos no Home Assistant

No KinKudos, entre com uma conta de responsável administrador. Em
**Configurações → Tokens de integração**, crie um token para o Home Assistant e
copie-o quando for exibido. O token vale por 90 dias e pode ser revogado na
mesma tela.

No Home Assistant, adicione o sensor sob a seção `sensor:` em
`configuration.yaml`. Use o endereço privado HTTPS da sua instalação.

```yaml
sensor:
  - platform: rest
    name: "KinKudos Pendências"
    unique_id: kinkudos_pending_requests
    resource: "https://kinkudos.example.test/api/v1/pending-requests/"
    headers:
      Authorization: !secret kinkudos_pending_authorization
    scan_interval: 60
    timeout: 5
    availability: >-
      {{ value_json is defined and value_json is mapping
         and value_json.pending_count is integer and value_json.pending_count >= 0 }}
    value_template: "{{ value_json.pending_count }}"
```

Em `secrets.yaml`, salve o cabeçalho completo, substituindo o valor de exemplo.

```yaml
kinkudos_pending_authorization: "Bearer SEU_TOKEN"
```

Recarregue a configuração. O sensor mostra `0` quando a fila está vazia. Se a
resposta não contiver uma contagem válida ou a conexão falhar, o sensor fica
indisponível. Ao expirar ou revogar o token, crie outro e atualize
`secrets.yaml`. A próxima consulta bem-sucedida restaura a contagem.
[Sensor REST do Home Assistant](https://www.home-assistant.io/integrations/sensor.rest/) · [Contrato OpenAPI](pending-requests.openapi.yaml)
