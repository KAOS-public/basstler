django.test.client.RequestFactory.query (new function)
  1. newly, through what it calls: changes field django.test.client.ClientMixin.exc_info [through generic]; raises builtins.ValueError [through generic]
  2. newly calls: django.test.client.AsyncRequestFactory.generic; django.test.client.RequestFactory._encode_json; django.test.client.RequestFactory.generic
django.test.client.Client.query (new function)
  3. newly, here: changes field django.test.client.Client.extra; changes field django.test.client.Client.headers; reads field redirect_chain [maybe]; reads field request [maybe]; reads field status_code [maybe]; reads field url [maybe]
  4. newly, through what it calls: changes field django.test.client.ClientMixin.exc_info [through query]; raises builtins.ValueError [through query]; raises django.test.client.RedirectCycleError [through _handle_redirects]
  5. newly calls: django.test.client.Client._handle_redirects; django.test.client.RequestFactory.query
django.test.client.AsyncClient.query (new function)
  6. newly, here: changes field django.test.client.AsyncClient.extra; changes field django.test.client.AsyncClient.headers; reads field redirect_chain [maybe]; reads field request [maybe]; reads field status_code [maybe]; reads field url [maybe]
  7. newly, through what it calls: changes field django.test.client.ClientMixin.exc_info [through query]; changes field redirect_chain [through _ahandle_redirects]; raises builtins.ValueError [through query]; raises django.test.client.RedirectCycleError [through _ahandle_redirects]
  8. newly calls: django.test.client.AsyncClient._ahandle_redirects; django.test.client.AsyncClient.request; django.test.client.RequestFactory.query
django.views.generic.base.RedirectView.query (new function)
  9. newly, here: reads field path [maybe]
  10. newly calls: django.views.generic.base.RedirectView.get
