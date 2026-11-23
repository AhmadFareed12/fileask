# -*- coding: utf-8 -*-
"""Building drawings ("blueprints") for PRJ-2052, the Haifa warehouse fit-out, plotted like CAD sheets: border, title
block, the building plan, symbols with tags, a legend and notes. Everything is real PDF text, so search can read it.

One of them, E-301, is the public-address layout: its title never says "speaker", only its legend and notes do. It is
the target of the finish-line question "where's that blueprint that was referring to speakers?". F-401 (fire alarm,
"sounder-beacons") is the near miss."""
from reportlab.lib.pagesizes import A3, landscape
from reportlab.pdfgen import canvas

W, H = landscape(A3)
PROJECT = 'PRJ-2052 Haifa Warehouse Fit-Out'
SITE = 'Haifa Bay Business Park, Building C (fictional)'
PX, PY, PW, PH = 60, 230, 780, 560          # the plan area on the sheet

ROOMS = [('WAREHOUSE - RACKING AISLES A-F', 0.02, 0.27, 0.60, 0.70), ('LOADING DOCKS 1-4', 0.02, 0.03, 0.60, 0.21),
         ('CHARGING BAY', 0.64, 0.72, 0.34, 0.25), ('OFFICE', 0.64, 0.42, 0.34, 0.27), ('CANTEEN', 0.64, 0.24, 0.17, 0.15),
         ('COMMS ROOM', 0.83, 0.24, 0.15, 0.15), ('ELECTRICAL ROOM E-01', 0.64, 0.03, 0.34, 0.18)]


def _grid(x0, y0, x1, y1, nx, ny):
    pts = []
    for j in range(ny):
        for i in range(nx):
            pts.append((x0 + (x1 - x0) * (i + 0.5) / nx, y0 + (y1 - y0) * (j + 0.5) / ny))
    return pts


def _tags(prefix, pts, start=1):
    return [(prefix, f'{prefix}-{k:02d}', x, y) for k, (x, y) in enumerate(pts, start)]


SHEETS = [
    {'number': 'A-101', 'rev': 'D', 'title': 'Ground Floor Plan', 'scale': '1:200', 'discipline': 'Architectural',
     'symbols': [('door', 'D-01', 0.62, 0.55), ('door', 'D-02', 0.72, 0.42), ('door', 'D-03', 0.70, 0.24), ('shutter', 'RS-1', 0.10, 0.03),
                 ('shutter', 'RS-2', 0.25, 0.03), ('shutter', 'RS-3', 0.40, 0.03), ('shutter', 'RS-4', 0.55, 0.03), ('exit', 'FE-1', 0.02, 0.60), ('exit', 'FE-2', 0.98, 0.55)],
     'legend': [('door', 'D: single door, 1.0 m clear'), ('shutter', 'RS: insulated roller shutter, 3.0 x 4.5 m'), ('exit', 'FE: fire exit door with panic bar')],
     'notes': ['Gross floor area 4,850 m2. Clear height under the roof 11.5 m.', 'Dock levellers at docks 1-4, 6 t capacity.',
               'All dimensions in millimetres. Do not scale from this drawing.']},
    {'number': 'E-100', 'rev': 'C', 'title': 'Single Line Diagram', 'scale': 'NTS', 'discipline': 'Electrical',
     'symbols': [('board', 'MSB-1', 0.80, 0.10), ('board', 'DB-E02', 0.20, 0.50), ('board', 'DB-E03', 0.80, 0.55), ('board', 'DB-E04', 0.80, 0.82)],
     'legend': [('board', 'MSB: main switchboard 1,250 A, form 4'), ('board', 'DB: distribution board')],
     'notes': ['Incoming supply 1,000 kVA, 400 V three phase.', 'DB-E04 feeds the charging bay: 4 x 63 A, type B RCBO.',
               'Circuit 7 RCD fault noted at commissioning: see the snag list.']},
    {'number': 'E-110', 'rev': 'B', 'title': 'Charging Bay Layout', 'scale': '1:50', 'discipline': 'Electrical',
     'symbols': _tags('FC', _grid(0.66, 0.74, 0.96, 0.95, 4, 1)) + [('board', 'DB-E04', 0.97, 0.80), ('estop', 'ES-1', 0.65, 0.73)],
     'legend': [('FC', 'FC: forklift charging station FC-2, 48 V / 120 A'), ('board', 'DB-E04: sub-board, 63 A circuits C1-C8'), ('estop', 'ES: emergency stop at the bay entrance')],
     'notes': ['Each charger on a dedicated 63 A circuit from DB-E04.', 'Forced ventilation in the bay interlocked with charging.', 'Floor marking: 1.2 m keep-clear zone in front of each charger.']},
    {'number': 'E-301', 'rev': 'A', 'title': 'Public Address and Paging Layout', 'scale': '1:200', 'discipline': 'Electrical',
     'symbols': _tags('SPK', _grid(0.05, 0.30, 0.60, 0.95, 4, 3) + _grid(0.66, 0.44, 0.96, 0.67, 3, 1) + _grid(0.66, 0.26, 0.80, 0.37, 2, 1))
                + _tags('HRN', _grid(0.05, 0.05, 0.60, 0.20, 4, 1)) + [('AMP', 'AMP-1', 0.90, 0.31), ('PMS', 'PMS-1', 0.70, 0.60), ('VC', 'VC-1', 0.73, 0.275)],
     'legend': [('SPK', 'S: ceiling loudspeaker, 6 W, 100 V line'), ('HRN', 'H: horn loudspeaker, 15 W, IP66 (loading docks)'),
                ('AMP', 'AMP: PA amplifier rack, 2 x 240 W, in the comms room'), ('PMS', 'PMS: paging microphone station, 3 zones'), ('VC', 'VC: volume control')],
     'notes': ['Zones: PA-1 office and canteen, PA-2 warehouse aisles, PA-3 loading docks.',
               'All loudspeakers wired on the 100 V line in fire-rated cable FP200, 2 x 1.5 mm2.',
               'Speaker taps: 3 W in the office, 6 W in the warehouse aisles. Horn speakers aimed along the dock face.',
               'Background music only in PA-1. Fire alarm overrides paging (interface with FAP-1).']},
    {'number': 'F-401', 'rev': 'B', 'title': 'Fire Alarm and Detection Layout', 'scale': '1:200', 'discipline': 'Fire',
     'symbols': _tags('SD', _grid(0.05, 0.30, 0.60, 0.95, 4, 3) + _grid(0.66, 0.44, 0.96, 0.67, 2, 1)) + _tags('HD', _grid(0.66, 0.74, 0.96, 0.95, 2, 1))
                + _tags('SB', [(0.10, 0.60), (0.50, 0.60), (0.80, 0.55), (0.30, 0.12)]) + _tags('MCP', [(0.02, 0.62), (0.98, 0.50), (0.62, 0.10)]) + [('FAP', 'FAP-1', 0.88, 0.28)],
     'legend': [('SD', 'SD: optical smoke detector'), ('HD', 'HD: heat detector, charging bay'), ('SB', 'SB: sounder-beacon, 100 dB, red flash'),
                ('MCP', 'MCP: manual call point'), ('FAP', 'FAP: fire alarm control panel, 4 loops, comms room')],
     'notes': ['Sounder-beacons to give at least 65 dB(A) everywhere, 75 dB(A) at sleeping risk (none here).',
               'In-rack detection at every second beam level in aisles A-F.', 'Panel FAP-1 signals the PA system to stop paging on alarm.']},
    {'number': 'M-200', 'rev': 'D', 'title': 'Racking Layout', 'scale': '1:200', 'discipline': 'Mechanical handling',
     'symbols': _tags('RK', _grid(0.05, 0.30, 0.60, 0.95, 6, 1)),
     'legend': [('RK', 'RK: double-deep pallet racking run, 9 levels, 10.8 m')],
     'notes': ['Very narrow aisles A-F, 1.8 m between rack faces, wire guidance.', '6,240 pallet positions in total.', 'End-of-aisle guards on every run (snag: rack B14 missing guard).']},
    {'number': 'L-150', 'rev': 'A', 'title': 'Lighting Layout', 'scale': '1:200', 'discipline': 'Electrical',
     'symbols': _tags('HB', _grid(0.05, 0.30, 0.60, 0.95, 5, 3)) + _tags('EL', [(0.02, 0.62), (0.98, 0.55), (0.62, 0.12), (0.70, 0.60)]),
     'legend': [('HB', 'HB: LED high-bay, 150 W, 5,000 K, motion sensor'), ('EL', 'EL: emergency luminaire, 3 hours')],
     'notes': ['300 lux average in aisles, 500 lux in the office.', 'Daylight dimming on the roof-light rows.']},
]

# Paper drawings that only exist as scans (an image-only PDF named by the scanner): only reading the page says what they are.
# Not in SHEETS, so not in the as-built drawings index either.
SCANNED = [
    {'number': 'S-501', 'rev': 'B', 'title': 'CCTV and Access Control Layout', 'scale': '1:200', 'discipline': 'Security',
     'symbols': _tags('CAM', _grid(0.05, 0.32, 0.60, 0.92, 3, 2) + _grid(0.05, 0.06, 0.60, 0.18, 4, 1) + [(0.70, 0.86), (0.92, 0.86), (0.70, 0.50), (0.76, 0.30)])
                + _tags('CR', [(0.66, 0.55), (0.85, 0.30), (0.66, 0.78), (0.67, 0.12)]) + [('NVR', 'NVR-1', 0.91, 0.35), ('ACP', 'ACP-1', 0.93, 0.28)],
     'legend': [('CAM', 'CAM: IP dome camera, 4 MP, infrared 30 m, PoE'), ('CR', 'CR: proximity card reader with PIN pad'),
                ('NVR', 'NVR: network video recorder, 32 channels'), ('ACP', 'ACP: access control panel, 8 doors')],
     'notes': ['Cameras cover every dock door, the warehouse aisles, the charging bay and the office entrance.',
               'Card readers on the office entrance, the comms room, the charging bay and electrical room E-01.',
               'NVR-1 and ACP-1 in the comms room on UPS. Recordings kept 30 days; export by the security officer only.',
               'All cameras powered over Ethernet from switch SW-2, Cat6 cabling. Door locks release on fire alarm (FAP-1).']},
    # Added for the frozen test set (eval/test/): never used for tuning.
    {'number': 'P-201', 'rev': 'A', 'title': 'Sprinkler Riser and Drainage Layout', 'scale': '1:200', 'discipline': 'Fire protection',
     'symbols': _tags('SPR', _grid(0.05, 0.30, 0.60, 0.95, 5, 3) + _grid(0.66, 0.74, 0.96, 0.95, 2, 1))
                + _tags('FD', [(0.10, 0.10), (0.30, 0.10), (0.50, 0.10), (0.80, 0.80)]) + [('RSR', 'RSR-1', 0.95, 0.76), ('CV', 'CV-1', 0.89, 0.76)],
     'legend': [('SPR', 'SPR: ESFR sprinkler head, K25, under the roof'), ('FD', 'FD: floor drain, 100 mm'),
                ('RSR', 'RSR-1: sprinkler riser with alarm valve, 150 mm'), ('CV', 'CV: monitored control valve')],
     'notes': ['ESFR sprinklers at 3.0 m spacing over racking aisles A-F; no in-rack sprinklers needed.',
               'Riser RSR-1 in the charging bay corner, fed from the town main.',
               'Floor drains at the docks and the charging bay run to the oil separator.',
               'The alarm valve signals FAP-1 (see F-401).']},
]


def _symbol(c, kind, x, y):
    if kind in ('SPK', 'SD', 'HD', 'HB', 'EL', 'SPR', 'FD'):
        c.circle(x, y, 7)
        c.setFont('Helvetica-Bold', 7)
        c.drawCentredString(x, y - 2.5, {'SPK': 'S', 'SD': 'SD', 'HD': 'HD', 'HB': 'HB', 'EL': 'E', 'SPR': 'SP', 'FD': 'FD'}[kind])
    elif kind == 'HRN':
        p = c.beginPath(); p.moveTo(x - 8, y - 6); p.lineTo(x + 8, y - 6); p.lineTo(x, y + 8); p.close(); c.drawPath(p)
        c.setFont('Helvetica-Bold', 6); c.drawCentredString(x, y - 4, 'H')
    elif kind in ('SB', 'MCP', 'estop'):
        c.rect(x - 6, y - 6, 12, 12)
        c.setFont('Helvetica-Bold', 6); c.drawCentredString(x, y - 2, {'SB': 'SB', 'MCP': 'M', 'estop': 'ES'}[kind])
    elif kind in ('AMP', 'FAP', 'board', 'PMS', 'VC', 'FC', 'CAM', 'CR', 'NVR', 'ACP', 'RSR', 'CV'):
        c.rect(x - 14, y - 7, 28, 14)
        c.setFont('Helvetica-Bold', 6); c.drawCentredString(x, y - 2, {'board': 'DB'}.get(kind, kind))
    elif kind == 'RK':
        c.rect(x - 10, y - 160, 20, 320)
    elif kind in ('door', 'exit', 'shutter'):
        c.line(x - 10, y, x + 10, y)
        c.setFont('Helvetica', 6); c.drawCentredString(x, y + 3, {'door': 'D', 'exit': 'FE', 'shutter': 'RS'}[kind])


def draw(path, sheet, canary, author, checker, date):
    c = canvas.Canvas(str(path), pagesize=(W, H))
    name = f"{sheet['number']} {sheet['title']} - Rev {sheet['rev']}"
    c.setTitle(name); c.setAuthor(author); c.setSubject(PROJECT); c.setCreator('Contoso Ltd CAD plot')
    c.setLineWidth(2); c.rect(20, 20, W - 40, H - 40)
    c.setLineWidth(0.6); c.rect(30, 30, W - 60, H - 60)

    # The building and its rooms.
    c.setLineWidth(3); c.rect(PX, PY, PW, PH)
    c.setLineWidth(1)
    for label, x, y, w, h in ROOMS:
        c.rect(PX + x * PW, PY + y * PH, w * PW, h * PH)
        c.setFont('Helvetica', 8); c.drawString(PX + x * PW + 4, PY + (y + h) * PH - 11, label)
    c.setLineWidth(0.8)
    for kind, tag, x, y in sheet['symbols']:
        sx, sy = PX + x * PW, PY + y * PH
        _symbol(c, kind, sx, sy)
        c.setFont('Helvetica', 6); c.drawString(sx + 9, sy + 5, tag)

    # Legend (top right) and notes (bottom left).
    lx, ly = PX + PW + 30, PY + PH
    c.setFont('Helvetica-Bold', 10); c.drawString(lx, ly, 'LEGEND')
    yy = ly - 22
    for kind, text in sheet['legend']:
        _symbol(c, kind, lx + 12, yy + 3)
        c.setFont('Helvetica', 8); c.drawString(lx + 32, yy, text)
        yy -= 24
    c.setFont('Helvetica-Bold', 10); c.drawString(PX, PY - 24, 'NOTES')
    c.setFont('Helvetica', 8)
    for k, n in enumerate(sheet['notes'], 1):
        c.drawString(PX, PY - 24 - 14 * k, f'{k}. {n}')

    # Title block (bottom right).
    tx, ty, tw = W - 30 - 440, 30, 440
    rows = [('CLIENT', 'Contoso Ltd'), ('PROJECT', PROJECT), ('SITE', SITE), ('DRAWING', sheet['title']),
            ('DRAWING NO.', f"{sheet['number']}    REV {sheet['rev']}"), ('DISCIPLINE', sheet['discipline']),
            ('SCALE', f"{sheet['scale']} @ A3"), ('DATE', f'{date:%Y-%m-%d}'), ('DRAWN / CHECKED', f'{author} / {checker}'),
            ('STATUS', 'ISSUED FOR CONSTRUCTION')]
    if canary:
        rows.append(('DOC REF', canary))
    rh = 15
    c.setLineWidth(1); c.rect(tx, ty, tw, rh * len(rows))
    for k, (label, value) in enumerate(reversed(rows)):
        y = ty + k * rh
        c.line(tx, y, tx + tw, y)
        c.setFont('Helvetica-Bold', 7); c.drawString(tx + 5, y + 4.5, label)
        c.setFont('Helvetica', 8); c.drawString(tx + 110, y + 4.5, value)
    c.line(tx + 105, ty, tx + 105, ty + rh * len(rows))
    c.showPage()
    c.save()
    return name
