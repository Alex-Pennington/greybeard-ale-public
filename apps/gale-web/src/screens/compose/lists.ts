// The two lists a screen reads to settle a send's service (compose/service.ts): the address book
// (book_list) and the services the core lists (services_list). Reads only. Until both have
// answered, no service is read from them and nothing is sent ("still loading").

import { useEffect, useState } from 'react';
import type { Api } from '../../core/api';
import { bookAddrs, servicesOf, type BookAddr, type ServiceRow } from './service';

export interface ServiceLists {
  /** The address book: undefined until it answers, null when it can't be read. */
  book: BookAddr[] | null | undefined;
  /** The services the core lists: null until it answers. */
  services: ServiceRow[] | null;
}

/** Both lists have answered. */
export function listsRead(l: ServiceLists): l is { book: BookAddr[] | null; services: ServiceRow[] } {
  return l.book !== undefined && l.services !== null;
}

export function useServiceLists(api: Api): ServiceLists {
  const [book, setBook] = useState<BookAddr[] | null | undefined>(undefined);
  const [services, setServices] = useState<ServiceRow[] | null>(null);
  useEffect(() => {
    let on = true;
    void api.book_list().then((r) => { if (on) setBook(bookAddrs(r)); });
    void api.services_list().then((r) => { if (on) setServices(servicesOf(r)); });
    return () => {
      on = false;
    };
  }, [api]);
  return { book, services };
}
