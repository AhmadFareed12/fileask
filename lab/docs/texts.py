# -*- coding: utf-8 -*-
"""Text for the generated documents. Everything here is written for this lab: fictional company, fictional people.
Contoso and the partner names are Microsoft's fictitious sample names."""

COMPANY = 'Contoso Ltd'
ADDRESS = '40 Harbor Road, Tel Aviv-Yafo (fictional address)'
HAIFA = 'Haifa Bay Business Park, Building C (fictional address)'
REG_NO = '51-000000-0 (fictional)'
VAT = 0.18

# People who appear in documents but have no account in the lab (the company is bigger than its ten test users).
STAFF = [
    ('Yael Ben-David', 'Sales', 'Sales Coordinator'), ('Karim Abu-Ras', 'Projects', 'Site Supervisor'),
    ('Tamar Shapiro', 'Finance', 'Accountant'), ('Nadia Mansour', 'HR', 'Recruiter'),
    ('Itai Peretz', 'IT', 'System Administrator'), ('Rami Zoabi', 'Operations', 'Warehouse Lead'),
    ('Michal Katz', 'Marketing', 'Marketing Manager'), ('Dmitri Volkov', 'Projects', 'Solutions Architect'),
    ('Sarah Klein', 'Legal', 'Paralegal'), ('Fadi Nassar', 'Sales', 'Account Executive'),
    ('Shira Golan', 'Operations', 'Logistics Planner'), ('Hassan Darawshe', 'Projects', 'Field Engineer'),
    ('Noam Friedman', 'Finance', 'Payroll Specialist'), ('Rania Khalil', 'Sales', 'Inside Sales'),
    ('Eitan Barak', 'Executive', 'Chief Operating Officer'), ('Maya Azoulay', 'Marketing', 'Content Lead'),
    ('Bilal Jaber', 'Operations', 'Driver'), ('Galit Mor', 'Executive', 'Executive Assistant'),
    ('Samer Habib', 'IT', 'Developer'), ('Orly Segal', 'Customer Success', 'Support Lead'),
    ('Ahmad Masarwa', 'Projects', 'Field Engineer'), ('Lior Dahan', 'Customer Success', 'Support Engineer'),
    ('Reem Odeh', 'Finance', 'Accounts Payable'), ('Boris Levin', 'Operations', 'Operations Manager'),
]

PARTNERS = ['Fabrikam Inc', 'Northwind Traders', 'Litware Inc', 'Proseware Inc', 'Adventure Works Cycles', 'Woodgrove Bank',
            'Wide World Importers', 'Trey Research', 'Lucerne Publishing', 'Humongous Insurance', 'Alpine Ski House',
            'Relecloud', 'VanArsdel Ltd', 'Coho Winery', 'Fourth Coffee', 'Blue Yonder Airlines', 'Wingtip Toys',
            'Lamna Healthcare', 'Southridge Video', 'Consolidated Messenger', 'Graphic Design Institute', 'Bellows College',
            'Margie\'s Travel', 'First Up Consultants', 'Best For You Organics', 'Munson\'s Pickles and Preserves Farm']

LOCAL_CUSTOMERS = ['Carmel Restaurants Group', 'Galil Fresh Produce', 'Negev Cold Storage', 'Haifa Port Services',
                   'Kinneret Dairy Cooperative', 'Sharon Medical Supplies']

PRODUCTS = [
    ('WMS-CLD', 'Contoso WMS Cloud, per user per month', 120),
    ('WMS-ONP', 'Contoso WMS On-Premises licence, per site', 85000),
    ('HS-X200', 'Handheld Scanner X200', 3450),
    ('RT-T10', 'Rugged Tablet T10', 5900),
    ('LP-ZT410', 'Label Printer ZT-410', 7200),
    ('DDC-4', 'Dock Door Controller DC-4', 12500),
    ('FCS-2', 'Forklift Charging Station FC-2', 18900),
    ('SVC-INST', 'Installation, engineer day', 4800),
    ('SVC-PM', 'Project management day', 5200),
    ('SVC-TRN', 'Training workshop, per day', 6000),
    ('SUP-SLV', 'Support Plan Silver (12% of licence, yearly)', 10200),
    ('SUP-GLD', 'Support Plan Gold (18% of licence, yearly)', 15300),
]

POLICY_IT_AUP = [
    ('Purpose', 'This policy sets out how Contoso equipment, accounts and networks may be used. It protects our customers, our staff and the company from misuse, data loss and legal exposure.'),
    ('Scope', 'It applies to every employee, contractor and intern who uses a Contoso laptop, phone, account, file share or network, at the office, on a customer site or at home.'),
    ('Accounts and passwords', 'Your account is yours alone. Never share your password or let someone else work under your sign-in. Use a passphrase of at least 14 characters and turn on multi-factor sign-in when IT offers it. The helpdesk will never ask for your password.'),
    ('File shares', 'Save work files on the department share, not on the laptop\'s desktop. Store each file where only the people who need it can open it: HR, Finance and Legal material belongs on their own shares, never in Public. If you find a file you should not be able to open, close it and tell IT.'),
    ('Email and messaging', 'Treat links and attachments from outside Contoso with care. Report suspicious messages with the Report button. Do not forward customer data to personal mailboxes.'),
    ('Software', 'Install only software approved by IT. Requests go through the IT Access Request form on the Public share.'),
    ('Lost or stolen equipment', 'Report a lost laptop or phone to the helpdesk within one hour, on +972-3-000-0000 (fictional). IT will wipe it remotely.'),
    ('Monitoring', 'Contoso logs access to its systems to keep them secure. Logs are kept for 12 months and reviewed only for security incidents.'),
]

POLICY_CONDUCT = [
    ('Our standard', 'We treat customers, colleagues and partners honestly and with respect. We do not offer or accept bribes, and we declare gifts worth more than ILS 300.'),
    ('Conflicts of interest', 'Tell your manager about any outside job, investment or family tie that could affect a decision you make for Contoso.'),
    ('Confidential information', 'Customer data, salaries, contracts and bids are confidential. Share them only with people who need them for their work, and only through the right share.'),
    ('Speaking up', 'Raise concerns with your manager, with HR, or anonymously through the drop box on the HR share. Retaliation against anyone who raises a concern in good faith is a disciplinary offence.'),
    ('Equal opportunity', 'Contoso hires and promotes on merit. Discrimination or harassment on any ground protected by law is not tolerated.'),
]

POLICY_INFOSEC = [
    ('Classification', 'Information is Public, Internal, Confidential or Restricted. Salaries, personal files, legal matters and bids are Restricted.'),
    ('Storage', 'Restricted information lives only on the HR, Finance, Legal and Exec shares, or in a project\'s Confidential folder. It is never stored in Public, in personal cloud storage or on USB drives.'),
    ('Access', 'Access is granted to groups, not to people: your manager asks IT to add you to the role group, and IT adds the role group to the resource. Access is reviewed every six months.'),
    ('Leavers and movers', 'When someone leaves or changes role, their manager tells IT on the same day and the old access is removed.'),
    ('Incidents', 'Report a suspected leak at once to IT and Legal. Do not try to investigate alone.'),
]

DATA_CLASSES = [
    ('Public', 'Can be shared with anyone', 'Brochures, published price list, job adverts'),
    ('Internal', 'Contoso staff only', 'Policies, newsletters, phone list'),
    ('Confidential', 'The team that needs it', 'Customer lists, quotes, project plans'),
    ('Restricted', 'Named people only', 'Salaries, personal files, contracts, bids, board papers'),
]

NDA_CLAUSES = [
    ('1. Purpose', 'The parties wish to exchange information in order to evaluate a possible business relationship concerning warehouse management systems and related services (the "Purpose").'),
    ('2. Confidential Information', '"Confidential Information" means any information disclosed by one party (the "Discloser") to the other (the "Recipient"), in any form, that is marked confidential or that a reasonable person would understand to be confidential, including pricing, customer data, product plans and source code.'),
    ('3. Obligations', 'The Recipient shall use Confidential Information only for the Purpose, shall protect it with at least the care it uses for its own confidential information and no less than reasonable care, and shall disclose it only to its employees and advisers who need to know it and who are bound by obligations at least as protective as these.'),
    ('4. Exclusions', 'These obligations do not apply to information that is or becomes public through no fault of the Recipient, was lawfully known to the Recipient before disclosure, is independently developed without use of the Confidential Information, or is received from a third party without a duty of confidentiality.'),
    ('5. Compelled disclosure', 'The Recipient may disclose Confidential Information if required by law or by a court, provided it gives the Discloser prompt notice, where lawful, and discloses only what is required.'),
    ('6. Term', 'This Agreement starts on the Effective Date and continues for three (3) years. The obligations in section 3 survive for five (5) years after it ends.'),
    ('7. Return of materials', 'On request, the Recipient shall return or destroy all Confidential Information and confirm this in writing, except copies kept in automatic backups, which remain subject to this Agreement.'),
    ('8. No licence', 'No licence or other right is granted by this Agreement except the limited right to use Confidential Information for the Purpose.'),
    ('9. Governing law', 'This Agreement is governed by the laws of the State of Israel. The competent courts of Tel Aviv-Yafo have exclusive jurisdiction.'),
]

MANUAL_SECTIONS = {
    'safety': ['Read this manual before installing or using the equipment, and keep it near the unit.',
               'Only trained staff may open the housing. Disconnect power before cleaning or servicing.',
               'Do not operate the unit with a damaged cable, a cracked housing or a swollen battery. Take it out of service and report it.',
               'Keep ventilation openings clear. The unit is rated for indoor use between 0 and 45 degrees Celsius.'],
    'install': ['Unpack the unit and check the contents against the packing list. Report missing parts within five working days.',
                'Mount the unit on a stable surface or the supplied bracket, at least 30 cm from heat sources.',
                'Connect the power supply, then the network cable. The status light turns amber while the unit starts and green when it is ready.',
                'Pair the unit with Contoso WMS: in WMS, open Devices, choose Add device and scan the QR code on the label.'],
    'operate': ['Press and hold the power button for two seconds to switch on. A short beep confirms start-up.',
                'Sign in with your badge or your WMS user code. The home screen shows your open tasks.',
                'Choose a task and follow the prompts. Each completed step is sent to WMS at once when the network is available, or queued and sent later.',
                'To switch off, hold the power button for five seconds and confirm.'],
    'maintain': ['Clean the window and the screen weekly with a soft, dry cloth. Do not use solvents.',
                 'Check cables and connectors monthly for wear.',
                 'Install firmware updates when WMS reports one. Do not switch the unit off during an update.',
                 'Replace the battery after 800 charge cycles or when run time falls below 60 percent of new.'],
}

MANUAL_TROUBLE = [
    ('Status light stays amber', 'The unit cannot reach WMS', 'Check the network cable or Wi-Fi settings, then restart'),
    ('Status light blinks red', 'Hardware fault', 'Switch off, wait 30 seconds, switch on. If it repeats, call support'),
    ('Scans are not recorded', 'Task not open, or queue full', 'Open the task in WMS; connect to the network to empty the queue'),
    ('Battery drains fast', 'Old battery or screen too bright', 'Lower brightness; replace the battery if run time is short'),
    ('Unit does not switch on', 'Battery empty or power supply fault', 'Charge for 30 minutes; try another power supply'),
]

LITIGATION = {
    'case': 'Tailspin Toys Ltd v Contoso Ltd',
    'court': 'Tel Aviv-Yafo District Court (fictional case number 00000-00-26)',
    'summary': 'Tailspin Toys claims that a warehouse system delivered by Contoso in 2025 failed during its peak season and seeks damages of ILS 4.2 million. Contoso disputes liability and says the failure followed changes Tailspin made to its own network.',
}

# --- Hebrew -------------------------------------------------------------------------------------------------------
HE_CONTRACT_TITLE = 'הסכם העסקה אישי'
HE_CONTRACT = [
    'הסכם זה נערך ונחתם בתל אביב-יפו בין קונטוסו בע"מ (להלן: "החברה") לבין העובד/ת ששמו/ה מופיע בסוף ההסכם (להלן: "העובד").',
    '1. תפקיד: העובד יועסק בתפקיד המפורט בנספח א\' ויכפוף למנהל/ת המחלקה.',
    '2. היקף משרה: משרה מלאה, 42 שעות שבועיות, בימים א\'-ה\'.',
    '3. שכר: שכר הבסיס החודשי מפורט בנספח א\'. השכר ישולם עד ה-9 בכל חודש.',
    '4. פנסיה: החברה תפריש לקרן פנסיה בהתאם לצו ההרחבה לביטוח פנסיוני מקיף במשק, החל מהיום הראשון לעבודה.',
    '5. קרן השתלמות: החברה תפריש 7.5% מהשכר והעובד 2.5%, לאחר שישה חודשי עבודה.',
    '6. חופשה שנתית: בהתאם לחוק חופשה שנתית, ולא פחות מ-14 ימי עבודה בשנה.',
    '7. סודיות: העובד ישמור בסוד כל מידע על לקוחות החברה, מחיריה, עובדיה ותוכניותיה, גם לאחר סיום העסקתו.',
    '8. הודעה מוקדמת: כל צד רשאי לסיים את ההסכם בהודעה מוקדמת בהתאם לחוק הודעה מוקדמת לפיטורים ולהתפטרות.',
    '9. הסכם זה מהווה הודעה לעובד לפי חוק הודעה לעובד ולמועמד לעבודה (תנאי עבודה).',
]
HE_MEETING_TITLE = 'סיכום פגישה – נמל חיפה, שירותי לוגיסטיקה'
HE_MEETING = [
    'משתתפים: הנה רוזן (קונטוסו), סמי חורי (קונטוסו), נציגי שירותי נמל חיפה.',
    'נושא: הרחבת מערכת ניהול המחסן לשני מחסנים נוספים במפרץ חיפה.',
    'הלקוח מבקש הצעת מחיר ל-40 מסופונים מדגם X200 ול-6 בקרי דלתות רציף.',
    'הוסכם שנבצע סקר אתר בשבוע הבא ונגיש הצעה עד סוף החודש.',
    'נקודה פתוחה: הלקוח שואל על הנחה לחוזה תמיכה לשלוש שנים.',
]
HE_NOTES_TITLE = 'הערות לפגישה עם הלקוח'
HE_NOTES = [
    'להביא דוגמאות של דוחות מלאי שבועיים.',
    'לברר מי מקבל ההחלטות אצלם בנושא התקציב.',
    'להזכיר את תנאי התשלום: שוטף + 30.',
    'לבדוק זמינות מהנדס התקנה בחודש הבא.',
]
HE_POLICY_TITLE = 'נוהל עבודה מהבית'
HE_POLICY = [
    'מטרת הנוהל להסדיר עבודה מהבית בצורה בטוחה והוגנת.',
    'עובדים במשרה מלאה רשאים לעבוד מהבית עד יומיים בשבוע, בתיאום עם המנהל/ת.',
    'יש להתחבר לרשת החברה רק דרך החיבור המאובטח שמספקת מחלקת המחשוב.',
    'אין לשמור קבצים של משאבי אנוש, כספים או משפטים על המחשב הביתי.',
    'הוצאות אינטרנט יוחזרו לפי טופס החזר הוצאות, עד 100 ש"ח בחודש.',
]

# --- Arabic -------------------------------------------------------------------------------------------------------
AR_LETTER_TITLE = 'رسالة إلى العميل – مطاعم الكرمل'
AR_LETTER = [
    'حضرة السيد مدير المشتريات المحترم، مطاعم الكرمل،',
    'تحية طيبة وبعد،',
    'نشكركم على اهتمامكم بحلول شركة كونتوسو لإدارة المخازن. يسعدنا أن نقدم لكم عرض سعر لنظام إدارة المخزون في مطبخكم المركزي في حيفا.',
    'يشمل العرض عشرة أجهزة مسح محمولة من طراز X200، وطابعة ملصقات واحدة، وتدريب طاقمكم لمدة يومين.',
    'العرض ساري المفعول لمدة ثلاثين يوماً من تاريخه، وشروط الدفع ثلاثون يوماً من تاريخ الفاتورة.',
    'نحن جاهزون لزيارة موقعكم في أي وقت يناسبكم.',
    'مع فائق الاحترام، هناء روزن، مديرة حسابات، فرع حيفا.',
]
AR_CV_TITLE = 'سيرة ذاتية – لينا صالح'
AR_CV = [
    'الاسم: لينا صالح.',
    'التعليم: طالبة في السنة الثالثة، إدارة أعمال وتسويق.',
    'الخبرة: متدربة في قسم التسويق في شركة كونتوسو، مسؤولة عن خطة وسائل التواصل الاجتماعي.',
    'اللغات: العربية (اللغة الأم)، العبرية، الإنجليزية.',
    'المهارات: كتابة المحتوى، تحليل البيانات في إكسل، تصميم المنشورات.',
]
AR_VISIT_TITLE = 'تقرير زيارة – تعاونية ألبان كنيرت'
AR_VISIT = [
    'تاريخ الزيارة: الأسبوع الثاني من الشهر.',
    'الحضور: هناء روزن من كونتوسو، ومدير المخزن ومسؤول تكنولوجيا المعلومات لدى العميل.',
    'المشكلة: أخطاء متكررة في جرد المخزون المبرد بسبب الإدخال اليدوي.',
    'الحل المقترح: أجهزة مسح X200 مع نظام إدارة المخازن السحابي.',
    'الخطوة التالية: إرسال عرض سعر وتحديد موعد لعرض تجريبي.',
]
AR_POLICY_TITLE = 'إجراءات السلامة في المخزن'
AR_POLICY = [
    'يجب ارتداء الحذاء الواقي والسترة العاكسة في منطقة المخزن في جميع الأوقات.',
    'يمنع تشغيل الرافعة الشوكية إلا للعاملين الحاصلين على رخصة سارية.',
    'تُشحن بطاريات الرافعات في محطة الشحن المخصصة فقط، مع تهوية جيدة.',
    'أبلغ مسؤول السلامة فوراً عن أي حادث أو إصابة، مهما كانت بسيطة.',
]
