# Corrections de l'Axe 2

Branche `axe2-implementation`, partie de la version des aînés (`cb807a5`).
Chemins relatifs au dossier `Fultang-Core/`.

## 1. Routes de l'interface

J'ai corrigé les chemins d'API écrits en dur dans 55 fichiers de l'interface : ils sont maintenant tous dans un seul fichier de routes.

- **Ajouté** : `Frontend/src/constants/apiRoutes.js`
- **Modifiés** :
  - `Frontend/src/GlobalComponents/` : `ChatWindow.jsx`, `MedicalStaffList.jsx`
  - `Frontend/src/Pages/AdminViews/` : `AddHospitalRoomModal.jsx`, `EditDrugInfosModal.jsx`, `EditExamInfosModal.jsx`, `EditMedicalStaffInfosModal.jsx`
  - `Frontend/src/Pages/Authentication/ForgottenPassword.jsx`
  - `Frontend/src/Pages/ComptaMatiere/Components/` : `AddAccountModal.jsx`, `BalanceSheet.jsx`, `IncomeStatement.jsx`
  - `Frontend/src/Pages/Doctor/ConsultationPage.jsx`
  - `Frontend/src/Pages/Nurse/` : `NurseAppointments.jsx`, `NurseAssignRoomModal.jsx`, `NurseHospitalizations.jsx`
  - `Frontend/src/Pages/Receptionist/` : `Appointments.jsx`, `ConvertRdvToVisitModal.jsx`, `CreateVisitModal.jsx`, `FinalizeHospitalizationModal.jsx`, `HospitalizedPatients.jsx`, `Receptionist.jsx`, `ScheduleAppointmentModal.jsx`, `ViewPatientDetailsModal.jsx`
  - `Frontend/src/Pages/Specialist/SpecialistConsultationPage.jsx`
  - `Frontend/src/Utils/` : `Provider.jsx`, `axiosInstance.js`, `axiosInstanceAccountant.js`, `axiosInstanceCompta.js`, `gatewayUrls.js`, `setupAuthRefresh.js`
  - `Frontend/src/hooks/useLaboratoryData.js`
  - `Frontend/src/services/` : `accountantApi.js`, `adminActivationApi.js`, `caissierApi.js`, `chambresApi.js`, `comptabiliteMatiereApi.js`, `demandeServiceApi.js`, `directorApi.js`, `doctorApi.js`, `dossiersApi.js`, `infrastructureApi.js`, `laboratoryApi.js`, `medecinsApi.js`, `medicalDossierApi.js`, `nurseApi.js`, `observationsApi.js`, `patientHistoryApi.js`, `patientRegistrationApi.js`, `patientTraceApi.js`, `patientsApi.js`, `personnelApi.js`, `pharmacistApi.js`, `platformAdminApi.js`, `prescriptionsApi.js`, `prestationsApi.js`, `primesApi.js`, `quittancesApi.js`, `rendezVousApi.js`, `servicesApi.js`, `sessionsApi.js`, `tenantConfigApi.js`, `visiteApi.js`

## 2. Accents et communication entre services

J'ai corrigé l'erreur 500 de la passerelle quand un prénom ou un service contient un accent.

J'ai corrigé les appels entre services : un fichier de routes et un seul client par service, qui transmet toujours l'établissement et l'utilisateur.

J'ai corrigé les valeurs inventées quand le personnel ne répond pas (« Médecin 3fa2b1c0 », service « Chirurgie » par défaut).

J'ai corrigé l'écriture en base pendant l'affichage d'un examen.

J'ai corrigé l'export vers l'agent clinique : il envoie sa clé, et il est limité à l'établissement de l'utilisateur.

- **Ajoutés** :
  - `backend/Medical-Monitoring/backend/core/interne/` : `__init__.py`, `client.py`, `entetes.py`, `routes.py`
  - `backend/Medical-Monitoring/backend/core/tests_interne.py`
  - `backend/api-gateway/tests/test_entetes_accents.py`
  - `backend/fultang-compta-financiere/apps/integration/routes.py`
- **Modifiés** :
  - `backend/api-gateway/app/main.py`
  - `backend/Medical-Monitoring/backend/core/authentication.py`
  - `backend/Medical-Monitoring/backend/medical_workflow/` : `personnel_names.py`, `scope.py`, `serializers.py`, `signals.py`
  - `backend/Medical-Monitoring/backend/patient/views.py`
  - `backend/clinical-agent/main.py`
  - `backend/fultang-compta-financiere/apps/integration/medical_client.py`
  - `backend/fultang-compta-financiere/config/authentication.py`
  - `Frontend/src/Pages/Receptionist/FinalizeHospitalizationModal.jsx`

## 3. Réglages par établissement (proposition de l'Axe 1)

J'ai corrigé les règles figées dans le code (ordre caisse/infirmier, 24 h, urgences, sortie). Ce sont maintenant des réglages par établissement, et chaque visite garde les réglages en vigueur à son ouverture.

- **Ajoutés** :
  - `backend/tenant-service/tenants/` : `parametres_catalogue.py`, `parametres.py`, `tests_parametres.py`, `migrations/0013_configuration_parametres.py`
  - `backend/Medical-Monitoring/backend/core/interne/parametres.py`
  - `backend/Medical-Monitoring/backend/medical_workflow/migrations/0018_visite_reglages.py`
  - `backend/Medical-Monitoring/backend/medical_workflow/tests/test_reglages_etablissement.py`
- **Modifiés** :
  - `backend/tenant-service/tenants/` : `models.py`, `views.py`
  - `backend/Medical-Monitoring/backend/core/interne/routes.py`
  - `backend/Medical-Monitoring/backend/medical_workflow/` : `models/visit.py`, `scope.py`, `serializers.py`, `views.py`

## 4. Paiement de la visite

J'ai corrigé la chaîne de paiement : c'est le serveur qui débloque la visite après la quittance, avec une table d'envoi qui réessaie en cas de coupure.

J'ai corrigé le cas du patient qui paie consultation et examen ensemble : sa visite restait bloquée.

J'ai corrigé le déblocage d'une visite par n'importe quel utilisateur : seule la caisse peut le faire.

- **Ajoutés** :
  - `backend/Medical-Monitoring/backend/medical_workflow/` : `views_interne.py`, `migrations/0019_visite_quittance.py`, `tests/test_paiement_serveur.py`
  - `backend/fultang-compta-financiere/apps/caisse/` : `models/message_sortant.py`, `migrations/0004_quittance_visite_message_sortant.py`, `management/__init__.py`, `management/commands/__init__.py`, `management/commands/relayer_messages.py`
  - `backend/fultang-compta-financiere/apps/integration/` : `relais.py`, `tests_relais.py`
- **Modifiés** :
  - `backend/Medical-Monitoring/backend/core/urls.py`
  - `backend/Medical-Monitoring/backend/medical_workflow/` : `models/visit.py`, `views.py`
  - `backend/fultang-compta-financiere/apps/caisse/` : `models/__init__.py`, `models/quittance.py`, `serializers/__init__.py`, `views/__init__.py`
  - `backend/fultang-compta-financiere/apps/integration/routes.py`
  - `Frontend/src/Pages/Cashier/PatientInvoiceModal.jsx`
  - `Frontend/src/services/visiteApi.js`

## 5. Identifiants à la place des noms

J'ai corrigé le poste « comptable » affiché « Comptable Matière » : le libellé vient maintenant du service du personnel.

J'ai corrigé les doubles rendez-vous : un même médecin ne peut plus avoir deux rendez-vous sur le même créneau.

J'ai corrigé le caissier jamais enregistré sur la quittance.

J'ai corrigé la prolongation de session : le nom et le service de l'agent sont relus, et un compte supprimé ou suspendu est refusé.

- **Ajoutés** :
  - `backend/Medical-Monitoring/backend/patient_informations/` : `migrations/0010_rendezvous_personnel_id.py`, `tests/endpoint_appointments/test_creneau_protege.py`
  - `backend/fultang-compta-financiere/apps/caisse/migrations/0005_quittance_caissier_uuid.py`
  - `backend/api-gateway/tests/test_refresh_relit_agent.py`
- **Modifiés** :
  - `backend/service-personnel/service_personnel/api/` : `views.py`, `urls.py`
  - `backend/Medical-Monitoring/backend/patient_informations/` : `models.py`, `serializers.py`
  - `backend/fultang-compta-financiere/apps/caisse/` : `models/quittance.py`, `serializers/__init__.py`, `views/__init__.py`
  - `backend/api-gateway/app/main.py`
  - `Frontend/src/Utils/personnelUtils.js`
  - `Frontend/src/Pages/Receptionist/ScheduleAppointmentModal.jsx`
  - `Frontend/src/Pages/Nurse/NurseAppointments.jsx`

## 6. Caisse et lits

J'ai corrigé la caisse qui ne voyait que les 10 premiers patients.

J'ai corrigé les tarifs gardés en mémoire, qui étaient communs à tous les établissements : chaque établissement a maintenant les siens.

J'ai corrigé l'urgence jamais facturée : la consultation reste due après les soins.

J'ai corrigé la redirection de patient, qui répondait « succès » sans rien faire.

J'ai corrigé l'affectation de lit, qui échouait toujours (identifiant de salle).

J'ai corrigé l'attribution d'un même lit à deux patients.

- **Ajoutés** :
  - `backend/Medical-Monitoring/backend/medical_workflow/` : `migrations/0020_hospitalisation_room_id_texte.py`, `tests/test_lits.py`
  - `backend/fultang-compta-financiere/apps/integration/tests_caisse_lectures.py`
- **Modifiés** :
  - `backend/Medical-Monitoring/backend/medical_workflow/` : `models/hospitalization.py`, `views.py`
  - `backend/fultang-compta-financiere/apps/integration/medical_client.py`
  - `backend/fultang-compta-financiere/apps/caisse/views/caissier_views.py`

## 7. Visite et dossier uniques

J'ai corrigé la possibilité d'ouvrir deux visites en même temps pour un même patient.

J'ai corrigé la création d'un second dossier pour la même personne.

J'ai corrigé les tests, qui tournaient « sans établissement » : ils tournent maintenant dans un établissement de test.

- **Ajoutés** :
  - `backend/Medical-Monitoring/backend/medical_workflow/tests/` : `contexte.py`, `test_visite_unique.py`
- **Modifiés** :
  - `backend/Medical-Monitoring/backend/medical_workflow/serializers.py`
  - `backend/Medical-Monitoring/backend/patient/serializers.py`
  - `backend/Medical-Monitoring/backend/medical_workflow/tests/` : `test_lits.py`, `test_paiement_serveur.py`, `test_reglages_etablissement.py`
  - `backend/Medical-Monitoring/backend/patient_informations/tests/endpoint_appointments/test_creneau_protege.py`
  - `backend/fultang-compta-financiere/apps/integration/tests_relais.py`
  - `Frontend/src/Pages/Receptionist/CreateVisitModal.jsx`
  - `Frontend/src/Utils/formatApiError.js`

## 8. Tout agent appartient à un établissement

J'ai corrigé la possibilité d'avoir un agent sans établissement : la base de données le refuse maintenant (colonne `tenant_id` obligatoire).

J'ai corrigé les comptes de l'hôpital Fultang, qui n'appartenaient à aucun établissement : ils sont rattachés à l'hôpital principal, avec ses bases existantes, sans aucune copie de données.

J'ai corrigé la connexion sans établissement : une adresse sans sous-domaine (localhost, démonstration) mène à l'hôpital principal ; une connexion, une création d'agent, un dépôt de papier ou une demande de service sans établissement sont refusés.

J'ai corrigé la migration des rendez-vous, qui échouait sur une vraie base PostgreSQL.

J'ai corrigé les tests du personnel qui supposaient encore un agent sans établissement.

- **Ajoutés** :
  - `rattacher_hopital_principal.sh`
  - `backend/tenant-service/tenants/` : `hopital_principal.py`, `management/__init__.py`, `management/commands/__init__.py`, `management/commands/rattacher_hopital_principal.py`
  - `backend/service-personnel/service_personnel/api/migrations/0012_etablissement_obligatoire.py`
  - `backend/api-gateway/tests/test_etablissement_par_defaut.py`
- **Modifiés** :
  - `backend/docker-compose.yml`
  - `backend/api-gateway/app/` : `config.py`, `main.py`, `tenant/resolver.py`
  - `backend/service-personnel/service_personnel/` : `service_personnel/settings.py`, `api/models.py`, `api/views.py`, `api/serializers.py`, `api/demande_service_views.py`, `api/tests.py`, `seed_data.py`, `seed_admin_only.py`
  - `backend/Medical-Monitoring/backend/patient_informations/migrations/0010_rendezvous_personnel_id.py`

## 9. Parcours patient : paiement par acte, sortie, ordre caisse/infirmier

J'ai corrigé la réalisation d'un examen et la remise d'un médicament sans paiement : le laboratoire et la pharmacie attendent le paiement à la caisse, sauf urgence selon le réglage de l'établissement.

J'ai corrigé la double délivrance d'un même médicament.

J'ai corrigé la sortie du patient : ce qui reste dû est toujours annoncé, et la sortie n'est refusée que si l'établissement l'exige (réglage « sortie.solde_exige »).

J'ai corrigé la fin de consultation : le médecin termine les soins, puis la visite attend la sortie à l'accueil.

J'ai corrigé l'infirmier qui travaillait avant la caisse : il attend le paiement quand l'établissement fait passer la caisse d'abord.

J'ai corrigé le « passer sans caisse » hors urgence et les hospitalisations en double pour une même visite.

J'ai corrigé un ancien test de résultat d'examen qui ne passait que par accident.

- **Ajoutés** :
  - `backend/Medical-Monitoring/backend/medical_workflow/migrations/0021_paiement_par_acte_soins_termines.py`
  - `backend/Medical-Monitoring/backend/medical_workflow/tests/test_paiement_par_acte.py`
- **Modifiés** :
  - `backend/Medical-Monitoring/backend/medical_workflow/` : `models/consultation.py`, `models/examination.py`, `models/visit.py`, `views.py`, `views_interne.py`, `serializers.py`
  - `backend/Medical-Monitoring/backend/core/urls.py`
  - `backend/Medical-Monitoring/backend/medical_workflow/tests/endpoint_consultations/test_exam_results.py`

## 10. Caisse : actes payés, médicaments, caisse de la veille

J'ai corrigé le calcul de ce que doit le patient : un acte n'est payé que si une quittance le nomme, au lieu d'une comparaison des totaux qui faisait passer « payé » un examen jamais encaissé.

J'ai corrigé la confirmation des paiements au suivi médical : la quittance nomme ses actes (visite, examens, médicaments) et le serveur les marque payés par la table d'envoi ; la visite payée est déduite de ces actes.

J'ai corrigé l'oubli des médicaments à la caisse : ils sont facturés au prix de la pharmacie, avec un avertissement quand le stock est insuffisant.

J'ai corrigé l'encaissement sur une caisse de la veille non clôturée, et le solde théorique qui ne comptait que le jour d'ouverture.

J'ai corrigé la liste des impayés, qui rechargeait tout le suivi médical pour chaque patient.

- **Ajoutés** :
  - `backend/fultang-compta-financiere/apps/caisse/migrations/0006_quittance_prestations.py`
  - `backend/fultang-compta-financiere/apps/integration/tests_actes_payes.py`
- **Modifiés** :
  - `backend/fultang-compta-financiere/apps/caisse/` : `models/quittance.py`, `models/caisse_journaliere.py`, `serializers/__init__.py`, `views/__init__.py`
  - `backend/fultang-compta-financiere/apps/integration/` : `medical_client.py`, `relais.py`, `routes.py`

## 11. Transactions de la comptabilité financière

J'ai corrigé les transactions ouvertes sur la mauvaise base : la création d'une quittance, d'un bon de commande ou d'un ordre de paiement tombait en erreur 500 dès qu'un établissement avait sa propre connexion, et le message de paiement n'était pas protégé par la même transaction que la validation.

- **Ajouté** : `backend/fultang-compta-financiere/config/tenant_routing/transactions.py`
- **Modifiés** :
  - `backend/fultang-compta-financiere/apps/caisse/` : `models/quittance.py`, `views/__init__.py`
  - `backend/fultang-compta-financiere/apps/sorties/` : `models/demande_achat.py`, `models/facture.py`, `views/__init__.py`
  - `backend/fultang-compta-financiere/apps/integration/relais.py`

## 12. Écrans de la caisse

J'ai corrigé l'écran de facturation : chaque acte dû est coché (consultation, examen, médicament, payables séparément), le montant est celui des actes cochés, et la quittance envoie la liste des actes payés au lieu que l'écran débloque lui-même la visite.

J'ai corrigé l'affichage de l'état des actes (à payer, payé, sans frais, indisponible), l'avertissement de caisse non clôturée, et le faux « Aucun impayé » affiché pendant le chargement.

- **Modifiés** :
  - `Frontend/src/Pages/Cashier/` : `PatientInvoiceModal.jsx`, `Cashier.jsx`, `PatientBillingPanel.jsx`, `PatientsList.jsx`, `components/CaisseContextBanner.jsx`

## 13. Laboratoire et pharmacie

J'ai corrigé la baisse du stock à la délivrance : c'est le serveur qui vérifie le stock, enregistre la vente et le fait baisser avant d'enregistrer la délivrance ; avant, c'était l'écran du pharmacien, et une page fermée entre les deux laissait partir le médicament sans baisse de stock.

J'ai corrigé la délivrance d'un médicament absent du catalogue ou en stock insuffisant, refusée avec un message clair ; un produit apporté par la famille ne sort pas du stock (réglage « produits.fournis_par »).

J'ai corrigé les écrans du pharmacien : médicament payé, urgence ou à envoyer à la caisse ; bouton de délivrance bloqué tant que ce n'est pas payé ; allergies lues à la bonne adresse et alerte en cas de conflit ; stock lu dans la comptabilité matière.

J'ai corrigé les écrans du laboratoire : la page de réception des prélèvements est enfin accessible ; un examen non payé n'est pas « en cours » ; erreurs lisibles.

- **Ajoutés** :
  - `backend/ComptaMatiere/apps/comptabilite_matiere/views/vente_pharmacie.py`
  - `Frontend/src/Utils/pharmacieStock.js`, `Frontend/src/Utils/allergies.js`
- **Modifiés** :
  - `backend/ComptaMatiere/apps/comptabilite_matiere/urls.py`
  - `backend/Medical-Monitoring/backend/core/interne/routes.py`
  - `backend/Medical-Monitoring/backend/medical_workflow/views.py`, `tests/test_paiement_par_acte.py`
  - `Frontend/src/Pages/Pharmacist/` : `PharmacistDelivery.jsx`, `PharmacistPrescriptions.jsx`
  - `Frontend/src/Pages/Laboratory/` : `LaboratoryAnalyse.jsx`, `LaboratoryNavLink.js`, `LaboratoryReception.jsx`, `LaboratoryResults.jsx`
  - `Frontend/src/hooks/useLaboratoryData.js`, `Frontend/src/Router/AppRouter.jsx`
  - `Frontend/src/services/pharmacistApi.js`, `Frontend/src/constants/apiRoutes.js`

## 14. Accueil, infirmier, médecin et dossier patient

J'ai corrigé l'accueil, qui n'avait plus ni la prise de rendez-vous ni la liste des visites en cours : la page « Visites en cours » montre l'étape de chaque patient et permet d'enregistrer sa sortie, avec le reste dû annoncé ; le généraliste est proposé pour un rendez-vous.

J'ai corrigé la recherche d'un patient par téléphone (avec ou sans espaces, avec ou sans +237).

J'ai corrigé la date de naissance : facultative pour un patient d'urgence sans pièce, au lieu d'une date fictive du 01/01/1900 (« 126 ans »).

J'ai corrigé les constantes vitales : la tension « 12/8 » est acceptée, et chaque valeur impossible est signalée avec un message clair.

J'ai corrigé les allergies lues par la pharmacie, et l'historique des visites du patient chez le médecin, qui manquait au-delà de la première page.

J'ai corrigé les écrans de l'infirmier, du médecin et du spécialiste (fin des soins, examens payés, dossier, lits) selon nos corrections du 28/11.

- **Ajoutés** :
  - `backend/Medical-Monitoring/backend/patient/migrations/0006_date_naissance_facultative.py`
  - `Frontend/src/Pages/Receptionist/VisitesEnCours.jsx`
  - `Frontend/src/Utils/antecedents.js`, `Frontend/src/Utils/constantesVitales.js`
- **Modifiés** :
  - `backend/Medical-Monitoring/backend/patient/` : `models/patient.py`, `views.py`
  - `backend/Medical-Monitoring/backend/patient_informations/` : `serializers.py`, `views.py`, `vital_thresholds.py`
  - `Frontend/src/Pages/Receptionist/` : `Appointments.jsx`, `ConvertRdvToVisitModal.jsx`, `CreateVisitModal.jsx`, `ScheduleAppointmentModal.jsx`, `receptionistNavLink.js`
  - `Frontend/src/Pages/Nurse/` : `ConfirmSaveParameters.jsx`, `ConsultationHistory.jsx`, `NurseAssignRoomModal.jsx`, `NurseHospitalizations.jsx`, `PatientManagement.jsx`, `PatientParameters.jsx`
  - `Frontend/src/Pages/Doctor/` : `ConsultationPage.jsx`, `DoctorComponents/ExamPrescriptionForm.jsx`, `DoctorComponents/ExamResults.jsx`, `DoctorPatientMedicalFolder.jsx`
  - `Frontend/src/Pages/Specialist/` : `SpecialistConsultationPage.jsx`, `SpecialistPatientDossier.jsx`
  - `Frontend/src/Router/` : `AppRouter.jsx`, `appRouterPaths.js`
  - `Frontend/src/Utils/` : `compute.js`, `formatApiError.js` ; `Frontend/src/services/` : `doctorApi.js`, `nurseApi.js`, `patientRegistrationApi.js`
  - `Frontend/src/constants/apiRoutes.js`

## 15. Nom du patient chez le médecin

J'ai corrigé « Inconnu » à la place du nom du patient dans les rendez-vous du médecin : sans visite ouverte dans son service, le médecin n'a pas encore accès au dossier complet ; l'écran affiche maintenant l'identité fournie avec le rendez-vous.

- **Modifié** : `Frontend/src/services/doctorApi.js`

## 16. Données de démonstration sur une base neuve

J'ai corrigé le chargement des données de démonstration, qui échouait sur une machine neuve faute d'établissement : la compta matière, la compta financière et les infrastructures chargent maintenant leurs données dans la base de l'hôpital principal.

J'ai corrigé une migration de la compta matière, qui écrivait dans la base par défaut au lieu de la base en cours de migration.

J'ai corrigé le stock de départ des produits de démonstration : il était saisi directement et le recalcul du stock l'effaçait ; il passe maintenant par une livraison d'ouverture, et le recalcul ne trouve plus rien à corriger.

- **Modifiés** :
  - `backend/ComptaMatiere/apps/comptabilite_matiere/management/commands/` : `seed_demo_matiere.py`, `recompute_stock.py`
  - `backend/ComptaMatiere/apps/comptabilite_matiere/migrations/0004_rapport_materiel_code_materiel_lignelivraison.py`
  - `backend/fultang-compta-financiere/apps/comptabilite/management/commands/seed_demo.py`
  - `backend/Gestion-Infrastructures/seed_infrastructure.py`

## 17. Écran des réglages de l'établissement

J'ai ajouté l'écran « Réglages » pour l'administrateur et le directeur de l'établissement : chaque réglage est affiché avec son libellé, son explication et sa valeur par défaut ; un enregistrement exige un motif, se confirme et crée une nouvelle version ; l'historique montre qui a changé quoi, quand et pourquoi.

J'ai corrigé l'enregistrement d'une version identique à celle en vigueur : il est refusé au lieu de créer une version vide.

J'ai corrigé l'affichage des réglages qu'aucun service n'applique encore (garant, assurance, remises, caution) : ils sont montrés comme « pas encore pris en compte » et ne peuvent pas être modifiés, au lieu de laisser croire qu'ils ont un effet.

- **Ajouté** : `Frontend/src/Pages/AdminViews/AdminReglagesPage.jsx`
- **Modifiés** :
  - `backend/tenant-service/tenants/` : `parametres.py`, `parametres_catalogue.py`, `views.py`, `tests_parametres.py`
  - `Frontend/src/services/tenantConfigApi.js`, `Frontend/src/constants/apiRoutes.js`
  - `Frontend/src/Router/` : `AppRouter.jsx`, `appRouterPaths.js`
  - `Frontend/src/Pages/AdminViews/newAdminNavLink.js`, `Frontend/src/Pages/Director/DirectorNavLink.js`

## 18. Socle comptable de la compta financière : moteur d'écritures, numérotation continue, contre-passation

Feuille de route de la comptabilité financière, package 1 (points 1.1 à 1.5) ; écarts API-1 et ECR-1 ; tâche 3 de la feuille de route du sous-groupe.

J'ai corrigé l'intangibilité des écritures (API-1) : une écriture validée et ses lignes ne peuvent plus être modifiées ni supprimées, ni par l'API (réponse 409 avec un message qui renvoie à la contre-passation) ni par le code (garde dans les modèles). Une écriture en brouillon reste modifiable.

J'ai ajouté un moteur d'écritures unique, par lequel passent désormais les sept endroits qui fabriquaient des écritures (quittance, dépense menue, facture fournisseur, ordre de paiement, report à nouveau, saisie manuelle, données de démonstration). Il refuse une écriture déséquilibrée (ECR-1), une ligne sans compte ou à la fois au débit et au crédit, un montant négatif, un exercice clôturé et une date hors de l'exercice ; si une règle refuse, rien n'est enregistré.

J'ai ajouté le paramétrage des comptes par établissement : le code demande un rôle (« caisse », « produits_prestations »…), jamais un numéro ; le compte retenu doit exister, être actif et appartenir à la classe attendue. Un état de conformité est lisible par l'API. Écart relevé et laissé pour décision : le plan de démonstration nomme 641 « Salaires », alors qu'en SYSCOHADA les salaires relèvent de la classe 66.

J'ai ajouté la numérotation continue des pièces : à la validation, chaque écriture reçoit un numéro par journal et par exercice (`JC-2026-000001`), attribué sous verrou de ligne, sans trou ni doublon même en cas de validations simultanées ; la série repart à 1 à chaque exercice. Les écritures déjà validées sont numérotées par une migration, dans l'ordre chronologique. Un contrôle de continuité liste les numéros manquants (API et onglet de l'écran « Journaux & Écritures »).

J'ai ajouté la contre-passation : depuis une écriture validée, l'écriture inverse est enregistrée au journal des opérations diverses, datée du même jour, liée à l'origine et validée ; le motif est obligatoire, une écriture ne se contre-passe qu'une fois, et une contre-passation ne se contre-passe pas. Une quittance dont l'écriture est annulée redevient « à comptabiliser ». L'action est tracée dans la piste d'audit.

J'ai corrigé le filtre par journal de l'écran « Journaux & Écritures », qui vidait la liste.

- **Ajoutés** :
  - `backend/fultang-compta-financiere/apps/comptabilite/` : `moteur.py`, `parametrage.py`, `tests_socle_ecritures.py`
  - `backend/fultang-compta-financiere/apps/comptabilite/models/` : `sequence_piece.py`, `parametre_compte.py`
  - `backend/fultang-compta-financiere/apps/comptabilite/migrations/` : `0008_socle_ecritures_numerotation_contre_passation.py`, `0009_numeroter_ecritures_validees_existantes.py`
- **Modifiés** :
  - `backend/fultang-compta-financiere/apps/comptabilite/models/` : `__init__.py`, `ecriture_comptable.py`
  - `backend/fultang-compta-financiere/apps/comptabilite/` : `serializers/__init__.py`, `views/__init__.py`, `tresorerie_helper.py`, `management/commands/seed_demo.py`
  - `backend/fultang-compta-financiere/apps/caisse/views/__init__.py`
  - `backend/fultang-compta-financiere/apps/sorties/views/__init__.py`
  - `Frontend/src/constants/apiRoutes.js`, `Frontend/src/services/accountantApi.js`
  - `Frontend/src/Pages/Accountant/Ecritures/EcrituresComptables.jsx`

Tests : 39 nouveaux tests, dans un établissement de test (dont un test de charge de validations simultanées, sur PostgreSQL). Aucun nouvel échec : les 47 échecs restants de la compta financière existaient déjà dans la version des aînés.

Après le premier passage des testeurs :

J'ai corrigé la présentation de l'écran « Journaux & Écritures », qui ne ressemblait pas aux autres pages du comptable et dont le tableau débordait : cartes, boutons et format des montants du thème du comptable, largeurs de colonnes fixées pour tenir sur un écran de portable (la colonne « Équilibre » ne figure plus que dans le détail : une écriture validée est toujours équilibrée), libellé tronqué avec infobulle, icônes à la place des émojis.

J'ai corrigé la confusion entre deux numéros affichés côte à côte : la colonne « N° de pièce » porte le numéro de l'écriture dans son journal (`JB-2026-000002`), la colonne « Pièce » devient « Justificatif » (la quittance d'origine, `QT-…`) ; le numéro interne `EC-…` ne figure plus que dans le détail. La page « Comptabilisation » annonce le numéro de pièce de l'écriture générée.

J'ai corrigé l'ordre du journal : à date égale, la dernière écriture validée passe en premier (serveur et écran).

J'ai corrigé le filtre par journal, d'où l'on ne pouvait plus revenir à « Tous les journaux » (de même pour le filtre des comptes du grand livre).

- **Modifiés** :
  - `Frontend/src/Pages/Accountant/Ecritures/EcrituresComptables.jsx`
  - `Frontend/src/Pages/Accountant/Quittances/Comptabilisation.jsx`
  - `backend/fultang-compta-financiere/apps/comptabilite/views/__init__.py`
