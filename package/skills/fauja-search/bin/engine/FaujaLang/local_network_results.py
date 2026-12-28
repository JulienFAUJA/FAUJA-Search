# SPDX-License-Identifier: MPL-2.0
"""Published result shapes for Windows network diagnostics."""


def _object(**fields):
    return {'type': 'object', 'properties': fields, 'required': list(fields), 'additionalProperties': False}


def _array(items):
    return {'type': 'array', 'items': items}


_TEXT = {'type': 'string'}
_INTEGER = {'type': 'integer'}
_NUMBER = {'type': 'number'}
_TEXT_OR_NULL = {'anyOf': [_TEXT, {'type': 'null'}]}

_CONNECTION = _object(protocole=_TEXT, LocalAddress=_TEXT, LocalPort=_INTEGER,
                      RemoteAddress=_TEXT, RemotePort=_INTEGER, etat=_TEXT,
                      OwningProcess=_INTEGER, processus=_TEXT_OR_NULL)
_CONNECTION['required'] = ['protocole', 'LocalAddress', 'LocalPort']

ROWS = {
    'RESEAU.PING': {
        'hote': _TEXT, 'envoyes': _INTEGER, 'recus': _INTEGER, 'perte_pct': _NUMBER,
        'essais': _array(_object(adresse=_TEXT_OR_NULL, nom=_TEXT_OR_NULL, etat=_TEXT,
                                 latence_ms={'anyOf': [_NUMBER, {'type': 'null'}]})),
    },
    'RESEAU.NETSTAT': {'connexions': _array(_CONNECTION)},
    'RESEAU.IPCONFIG': {'interfaces': _array(_object(
        interface=_TEXT, id=_INTEGER, adresses=_array(_TEXT), passerelles=_array(_TEXT),
        dns=_array(_TEXT), etat=_TEXT,
    ))},
    'RESEAU.ROUTES': {'routes': _array(_object(
        InterfaceAlias=_TEXT, InterfaceIndex=_INTEGER, DestinationPrefix=_TEXT,
        NextHop=_TEXT, RouteMetric=_INTEGER, InterfaceMetric=_INTEGER,
    ))},
    'RESEAU.VOISINS': {'voisins': _array(_object(
        InterfaceAlias=_TEXT, InterfaceIndex=_INTEGER, IPAddress=_TEXT,
        LinkLayerAddress=_TEXT_OR_NULL, etat=_TEXT,
    ))},
    'RESEAU.VPN_LISTER': {
        'profils': _array(_object(
            profil=_TEXT, id=_TEXT, etat=_TEXT, tunnel=_TEXT, fournisseur=_TEXT,
            tous_utilisateurs={'type': 'boolean'},
        )),
        'avertissements': _array(_TEXT),
    },
}


def result_schema(operation):
    return _object(schema_version=_INTEGER, action={'type': 'string', 'enum': [operation]},
                   duree_ms={'type': 'number'}, **ROWS[operation])
