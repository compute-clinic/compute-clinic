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

## 18. Talla rangé parmi les caissiers

J'ai corrigé le compte de démonstration de Paul Talla : il est caissier mais était enregistré comme comptable financier, et son rôle était corrigé à la main par son adresse e-mail à trois endroits. Il est maintenant dans la table des caissiers, avec le même identifiant (ses quittances et sa caisse restent à son nom), et le rôle vient toujours de la table du poste, jamais de l'adresse.

J'ai corrigé le changement de poste au chargement des comptes : il garde l'identifiant de l'agent au lieu de le supprimer puis le recréer, et il se fait d'un seul bloc (l'ancienne fiche ne disparaît que si la nouvelle est créée).

- **Modifiés** :
  - `backend/service-personnel/service_personnel/seed_data.py`, `backend/service-personnel/service_personnel/api/views.py`
  - `backend/fultang-compta-financiere/apps/comptabilite/audit_helper.py`
  - `Frontend/src/Utils/Provider.jsx`

## 19. Réglages du document de l'Axe 1

J'ai repris le catalogue complet du document de l'Axe 1 (« analyse des workflows », tableau 3) : 41 réglages en 7 domaines, avec les valeurs par défaut observées sur le terrain. Ceux qu'aucun service n'applique encore sont signalés à l'écran ; leur valeur est enregistrée et prendra effet quand le service concerné les lira.

J'ai corrigé les droits sur les réglages selon la section 5.1 : l'administrateur de la plateforme règle l'établissement à sa création, l'administrateur de l'établissement en exploitation ; le directeur consulte les réglages et leur historique sans les modifier.

J'ai ajouté le troisième niveau de réglage (section 5.1) : des valeurs propres à un service ou à un médecin, gardées dans chaque version.

J'ai ajouté les quatre modèles d'établissement de la section 5.2 (hôpital public, hôpital privé, clinique, petit hôpital ou centre de santé), que l'administrateur de la plateforme peut dupliquer et adapter, et l'étape « Fonctionnement » de l'assistant de création (section 5.3).

J'ai ajouté les vérifications de cohérence de la section 5.4 à l'enregistrement, le journal de chaque modification (section 5.5) et l'invalidation du cache des réglages au service médical (section 6).

J'ai corrigé la validité d'une consultation payée (socle n° 6) : elle se règle en jours (0 : chaque visite est payée) et, à son retour, le patient dont la consultation est encore valable ne repasse pas par la caisse, dans la portée réglée (même médecin, même service ou tout l'établissement).

J'ai gardé le fonctionnement en place de l'hôpital principal par une version explicite, pour que les nouveaux défauts ne le changent pas sans décision.

- **Ajoutés** :
  - `backend/tenant-service/tenants/migrations/0014_parametres_surcharges_et_modeles.py`, `0015_modeles_et_reglages_hopital_principal.py`
  - `backend/Medical-Monitoring/backend/medical_workflow/migrations/0022_visite_consultation_reprise.py`
  - `Frontend/src/GlobalComponents/Reglages/` : `ChampReglage.jsx`, `ReglagesFormulaire.jsx`, `SurchargesEditeur.jsx`, `HistoriqueReglages.jsx`, `reglagesOutils.js`
  - `Frontend/src/Pages/PlatformAdmin/CreateTenant/StepFonctionnement.jsx`
  - `Frontend/src/Pages/PlatformAdmin/Establishments/ReglagesConfigSection.jsx`
  - `Frontend/src/Pages/PlatformAdmin/Modeles/ModelesEtablissementPage.jsx`
- **Modifiés** :
  - `backend/tenant-service/tenants/` : `parametres_catalogue.py`, `parametres.py`, `models.py`, `views.py`, `serializers.py`, `urls.py`, `tests_parametres.py`
  - `backend/Medical-Monitoring/backend/` : `core/interne/parametres.py`, `core/views.py`, `core/urls.py`, `medical_workflow/models/visit.py`, `medical_workflow/views.py`, `medical_workflow/tests/test_reglages_etablissement.py`, `medical_workflow/tests/test_paiement_par_acte.py`
  - `Frontend/src/Pages/AdminViews/AdminReglagesPage.jsx`
  - `Frontend/src/Pages/PlatformAdmin/` : `CreateTenant/CreateTenantWizard.jsx`, `Establishments/configCategories.js`, `platformAdminNavLink.js`
  - `Frontend/src/Router/` : `AppRouter.jsx`, `appRouterPaths.js`
  - `Frontend/src/constants/apiRoutes.js`, `Frontend/src/services/platformAdminApi.js`, `Frontend/src/services/tenantConfigApi.js`

## 20. Administrateur de la plateforme sur une adresse sans sous-domaine

J'ai corrigé une erreur que j'avais introduite avec l'hôpital principal par défaut : sur une adresse sans sous-domaine, le jeton de l'administrateur de la plateforme, qui n'appartient à aucun établissement, était refusé, et le back-office de la plateforme (liste des établissements comprise) ne fonctionnait plus. L'établissement par défaut ne s'applique plus à lui ; un vrai sous-domaine d'établissement reste contrôlé.

- **Modifiés** : `backend/api-gateway/app/tenant/resolver.py`, `backend/api-gateway/app/main.py`, `backend/api-gateway/tests/test_etablissement_par_defaut.py`

## 21. Réglages de l'Axe 1, lot 1 : parcours et résultats

J'ai fait agir six réglages du document de l'Axe 1 qui ne dépendaient d'aucune réponse de terrain :

J'ai corrigé la prise des paramètres : selon le réglage (toujours, jamais, selon le médecin, ou selon le type de consultation, sans paramètres chez le spécialiste), une visite peut aller du paiement directement au médecin ; en urgence, les paramètres sont toujours pris.

J'ai ajouté les jours de consultation et le rendez-vous obligatoire, médecin par médecin : l'accueil ne peut pas orienter un patient vers un médecin un jour où il ne consulte pas, ni sans rendez-vous du jour quand ce médecin l'exige, et on ne peut pas lui prendre de rendez-vous un jour sans consultation. L'urgence passe toujours.

J'ai fait appliquer par la caisse le réglage de l'entretien aux urgences : s'il n'est pas facturé, la consultation d'urgence est à 0.

J'ai ajouté la remise des résultats au patient au laboratoire, avec un bon imprimé : elle suit le réglage de l'établissement (au laboratoire, sur reçu, ou par le médecin) et la refuse pour un patient hospitalisé ou aux urgences quand l'établissement réserve ses résultats au médecin.

- **Ajoutés** :
  - `backend/Medical-Monitoring/backend/medical_workflow/regles_parcours.py`
  - `backend/Medical-Monitoring/backend/medical_workflow/migrations/0023_visite_parametres_dispenses.py`, `0024_examen_remise_au_patient.py`
  - `backend/Medical-Monitoring/backend/medical_workflow/tests/test_regles_parcours.py`, `test_remise_resultats.py`
- **Modifiés** :
  - `backend/Medical-Monitoring/backend/` : `core/interne/parametres.py`, `medical_workflow/models/visit.py`, `medical_workflow/models/examination.py`, `medical_workflow/views.py`, `medical_workflow/serializers.py`, `medical_workflow/personnel_names.py`, `patient_informations/serializers.py`
  - `backend/fultang-compta-financiere/apps/integration/` : `medical_client.py`, `tests_actes_payes.py`
  - `backend/tenant-service/tenants/parametres_catalogue.py`
  - `Frontend/src/Pages/Laboratory/LaboratoryHistory.jsx`, `Frontend/src/hooks/useLaboratoryData.js`, `Frontend/src/services/laboratoryApi.js`, `Frontend/src/constants/apiRoutes.js`

## 22. Réglages de l'Axe 1, lot 2 : caisse

J'ai fait agir cinq réglages de caisse du document de l'Axe 1 :

J'ai corrigé l'assurance : un établissement qui ne la pratique pas refuse le paiement par assurance, et la caisse ne propose plus ce mode de paiement.

J'ai ajouté le carnet (« dossier malade ») vendu à l'inscription : il est dû à la caisse à la première visite du patient.

J'ai ajouté la facturation à l'unité des actes infirmiers (pansements…), au prix de la prestation du même nom ou de type Soins ; sans prix défini, l'acte est signalé « tarif à définir » au lieu d'un prix inventé. Un soin se rattache à la visite en cours du patient. L'hôpital principal garde ses soins non facturés.

J'ai ajouté le paiement différé des examens : le laboratoire peut faire l'examen avant son paiement, qui reste dû.

J'ai ajouté le prix de la journée d'hospitalisation selon la catégorie de la chambre ; sans grille, le forfait actuel reste appliqué.

J'ai corrigé le reste dû d'une visite (sortie) : il compte aussi le carnet et les soins facturés.

- **Ajoutés** :
  - `backend/fultang-compta-financiere/apps/integration/reglages.py`, `apps/integration/tests_reglages_caisse.py`
  - `backend/Medical-Monitoring/backend/medical_workflow/migrations/0025_carnet_et_soins_factures.py`, `medical_workflow/tests/test_reglages_caisse.py`
  - `backend/tenant-service/tenants/migrations/0016_hopital_principal_soins_non_factures.py`
- **Modifiés** :
  - `backend/fultang-compta-financiere/` : `apps/integration/medical_client.py`, `apps/integration/routes.py`, `apps/caisse/views/__init__.py`, `apps/caisse/serializers/__init__.py`, `config/views.py`, `config/urls.py`
  - `backend/Medical-Monitoring/backend/` : `core/interne/parametres.py`, `medical_workflow/models/visit.py`, `medical_workflow/models/hospitalization.py`, `medical_workflow/views.py`, `medical_workflow/views_interne.py`, `medical_workflow/serializers.py`, `patient/views.py`
  - `backend/tenant-service/tenants/` : `parametres.py`, `parametres_catalogue.py`
  - `Frontend/src/Pages/Cashier/PatientInvoiceModal.jsx`

## 23. Réglages de l'Axe 1, lot 3 : accueil

J'ai corrigé l'encaissement : la caisse ne contrôlait aucun rôle, n'importe quel agent connecté (médecin, infirmier…) pouvait créer une quittance ou ouvrir la caisse. Seuls le caissier, le comptable financier et l'administrateur encaissent ; l'accueil aussi quand l'établissement le fait encaisser (réglage « point d'encaissement »).

J'ai ajouté la page « Encaissement » de l'accueil, visible seulement quand l'accueil encaisse : caisse du jour (ouverture, clôture) et encaissement des patients, avec la même fenêtre que la caisse. Une entrée de menu peut désormais dépendre d'un réglage de l'établissement.

J'ai ajouté le ticket numéroté du jour : donné à l'ouverture de la visite (hors urgence), affiché à l'accueil et à la caisse, qui sert dans l'ordre des tickets.

- **Ajoutés** :
  - `backend/Medical-Monitoring/backend/medical_workflow/migrations/0026_visite_ticket.py`
  - `backend/fultang-compta-financiere/apps/caisse/tests_qui_encaisse.py`
  - `Frontend/src/Pages/Receptionist/Encaissement.jsx`
- **Modifiés** :
  - `backend/fultang-compta-financiere/` : `config/permissions.py`, `apps/caisse/views/__init__.py`, `apps/integration/medical_client.py`
  - `backend/Medical-Monitoring/backend/` : `core/interne/parametres.py`, `medical_workflow/models/visit.py`, `medical_workflow/views.py`, `medical_workflow/serializers.py`, `medical_workflow/tests/test_reglages_caisse.py`
  - `backend/tenant-service/tenants/parametres_catalogue.py`
  - `Frontend/src/GlobalComponents/DashBoard.jsx`, `Frontend/src/Pages/Receptionist/` : `receptionistNavLink.js`, `CreateVisitModal.jsx`, `VisitesEnCours.jsx`, `Frontend/src/Pages/Cashier/PatientsList.jsx`, `Frontend/src/Router/` : `AppRouter.jsx`, `appRouterPaths.js`

## 24. Hospitalisation facturée jusqu'à la sortie

J'ai corrigé la facturation du séjour : quand le médecin demandait la sortie, l'hospitalisation passait « en cours de sortie » et disparaissait de la caisse, si bien que la sortie financière était validée et le patient partait sans payer son séjour. Le séjour est maintenant facturé jusqu'à la sortie comprise, compté dans le reste dû de la visite, et la sortie financière est refusée tant qu'il n'est pas payé quand l'établissement exige le solde.

- **Ajouté** : `backend/Medical-Monitoring/backend/medical_workflow/migrations/0027_hospitalisation_paiement.py`
- **Modifiés** :
  - `backend/Medical-Monitoring/backend/medical_workflow/` : `models/hospitalization.py`, `views.py`, `views_interne.py`, `serializers.py`, `tests/test_reglages_caisse.py`
  - `backend/fultang-compta-financiere/apps/integration/` : `medical_client.py`, `tests_reglages_caisse.py`

## 25. Orientation vers un spécialiste suivie jusqu'à l'accueil

J'ai corrigé l'orientation vers un spécialiste : le médecin l'enregistrait, mais aucun écran ne la lisait. L'accueil voit maintenant, dans « Visites en cours », les orientations à organiser, et ouvre la visite chez le spécialiste en un clic ; la visite est reliée à l'orientation, qui ne peut être ouverte qu'une fois. Le réglage de l'Axe 1 « orientation payante » agit : s'il est désactivé, la visite chez le spécialiste est couverte par le paiement de la visite d'origine.

- **Ajouté** : `backend/Medical-Monitoring/backend/medical_workflow/migrations/0028_orientation_visite_creee.py`
- **Modifiés** :
  - `backend/Medical-Monitoring/backend/` : `core/api.py`, `core/interne/parametres.py`, `medical_workflow/models/consultation.py`, `medical_workflow/views.py`, `medical_workflow/serializers.py`, `medical_workflow/tests/test_regles_parcours.py`
  - `backend/tenant-service/tenants/parametres_catalogue.py`
  - `Frontend/src/Pages/Receptionist/` : `VisitesEnCours.jsx`, `CreateVisitModal.jsx`, `Frontend/src/constants/apiRoutes.js`

## 26. Lancement en une commande, sous Windows et sous Ubuntu

J'ai ajouté le lancement en une commande : `demarrer.sh` sous Ubuntu, `demarrer.bat` sous Windows. Le script vérifie Docker et la mémoire, crée la configuration manquante, construit et lance les conteneurs, charge les données de démonstration au premier lancement, les rattache à l'hôpital principal, puis teste l'interface, la passerelle et six comptes. La notice est dans `DEMARRAGE.md`.

J'ai corrigé les réglages de l'hôpital principal sur une machine neuve : l'hôpital n'existait pas encore quand les migrations posaient son fonctionnement en place, et il prenait donc les valeurs par défaut du catalogue (paiement avant les soins aux urgences, actes infirmiers facturés…). La commande de rattachement pose maintenant ces réglages en créant l'hôpital.

J'ai repris les corrections de lancement qui manquaient sur cette branche : fins de ligne Linux imposées aux scripts (sans elles, un clone Windows ne démarre pas), attente d'une vraie connexion à la base par le personnel, une minute de démarrage accordée aux bases, contrôle de santé du personnel sur son port, et modèle `.env.email.example` pour le service des établissements.

- **Ajoutés** : `demarrer.sh`, `demarrer.bat`, `DEMARRAGE.md`, `.gitattributes`, `backend/tenant-service/.env.email.example`
- **Modifiés** :
  - `backend/tenant-service/tenants/` : `hopital_principal.py`, `management/commands/rattacher_hopital_principal.py`, `tests_parametres.py`
  - `backend/service-personnel/entrypoint.sh`
  - `backend/docker-compose.yml` et les `docker-compose.yml` de `Medical-Monitoring`, `Gestion-Infrastructures`, `fultang-compta-financiere`, `ComptaMatiere`, `tenant-service`

## 27. Écran du médecin : allergie, hospitalisation

J'ai corrigé l'alerte allergie à la prescription : c'était une fenêtre du navigateur, que l'on valide d'un geste sans la lire ; c'est maintenant une fenêtre de l'application qui nomme l'allergie et sa manifestation, avec « Ne pas prescrire » et un bouton rouge « Prescrire quand même ».

J'ai corrigé l'affichage du statut de l'hospitalisation : le médecin voyait le code brut « EN_ATTENTE_LIT » ; il voit maintenant « En attente du lit », « Hospitalisé », « En cours de sortie »…

J'ai corrigé la liste des services proposés pour une hospitalisation : elle contenait des services sans aucun lit (caisse, laboratoire…), où le patient restait bloqué faute de salle ; seuls les services qui ont des lits sont maintenant proposés.

- **Modifiés** :
  - `Frontend/src/Utils/allergies.js`
  - `Frontend/src/Pages/Doctor/ConsultationPage.jsx`, `Frontend/src/Pages/Specialist/SpecialistConsultationPage.jsx`

## 28. Parcours patient rejoué à l'écran : laboratoire, hospitalisation, sortie

J'ai corrigé le séjour facturé à 0 FCFA : dans les tarifs, « Hospitalisation (6+ jours) » à 0 FCFA écrasait le prix du type ; le séjour passait « sans frais » et le patient sortait sans le payer. Un tarif à 0 n'écrase plus le prix d'un type.

J'ai corrigé la fin du séjour : aucun écran n'appelait la sortie financière, l'hospitalisation restait « en cours de sortie » et le lit occupé. Le séjour se termine maintenant de lui-même quand la caisse l'encaisse après la sortie médicale ; l'infirmière peut aussi « Clore le séjour » (refusé par le serveur si l'établissement exige le solde et qu'il n'est pas payé).

J'ai corrigé les soins dans le dossier (HOS-A2) : le serveur ne savait pas relire les soins d'un patient, et l'écran n'affichait que ceux « sans visite », alors que chaque soin est rattaché à la visite. Les soins du séjour s'affichent, datés (médical 0029).

J'ai corrigé le dossier vu par l'infirmière : nom du médecin au lieu de son identifiant, statut réel de l'examen et résultat validé lisible.

J'ai corrigé les écrans du laboratoire et du médecin : statuts d'examen en clair (« Prélevé », « Résultat saisi », « Validé ») au lieu des codes bruts, la liste et la fiche disent la même chose.

J'ai corrigé les refus des règles de l'établissement : l'écran montrait « Vous n'avez pas les droits » ; il montre maintenant la raison donnée par le serveur (par exemple « Patient hospitalisé : les résultats sont remis au médecin seulement »).

J'ai corrigé la sortie médicale : le type de sortie se tapait en code dans une fenêtre du navigateur (« AUTORISEE, CONTRE_AVIS ou EVASION ») ; c'est maintenant un choix dans une fenêtre de l'application.

J'ai corrigé l'hospitalisation : seuls les services qui ont des lits sont proposés (le nombre de places était lu dans le mauvais champ) ; les salles portent le nom du service au lieu de « Service #6 » ; « Administrer un soin » n'est plus proposé avant l'affectation d'un lit (HOS-A1).

J'ai retiré les références internes affichées à l'utilisateur (« CORR-A4-002 », « RG-WP-013 »…), et le médecin est prévenu s'il termine une consultation sans diagnostic.

- **Ajoutés** : `backend/Medical-Monitoring/backend/medical_workflow/migrations/0029_soin_date_heure.py`, `Frontend/src/Utils/statutExamen.js`
- **Modifiés** :
  - `backend/Medical-Monitoring/backend/` : `patient/views.py`, `medical_workflow/models/hospitalization.py`, `medical_workflow/serializers.py`, `medical_workflow/views_interne.py`, `medical_workflow/tests/test_reglages_caisse.py`
  - `backend/fultang-compta-financiere/apps/integration/` : `medical_client.py`, `tests_reglages_caisse.py`
  - `Frontend/src/` : `Utils/formatApiError.js`, `constants/apiRoutes.js`, `Pages/Laboratory/` (`LaboratoryReception.jsx`, `LaboratoryAnalyse.jsx`, `LaboratoryResults.jsx`, `LaboratoryHistory.jsx`), `Pages/Nurse/` (`NurseHospitalizations.jsx`, `NurseAssignRoomModal.jsx`, `ConsultationHistory.jsx`, `PatientParameters.jsx`), `Pages/Doctor/` (`ConsultationPage.jsx`, `DoctorExamsList.jsx`), `Pages/Receptionist/ScheduleAppointmentModal.jsx`, `Pages/ComptaMatiere/EmitNeed.jsx`

## 29. Accueil, rendez-vous et caisse : cas particuliers rejoués à l'écran

J'ai corrigé les doublons de patients (ACC-3) : sans date de naissance, rien n'était vérifié ; l'accueil est maintenant prévenu quand un patient de même nom et de même téléphone existe déjà, et peut renoncer.

J'ai corrigé le nom du médecin des rendez-vous : l'accueil affichait « Dr. #A6272138 » ; le serveur renvoie maintenant le nom avec chaque rendez-vous.

J'ai corrigé le solde théorique de la caisse (CAI-6) : une quittance encaissée avant le début nominal de la période (caisse « 07h–19h » ouverte à 5 h) n'était pas comptée. La caisse compte depuis son ouverture réelle, et le solde d'une caisse ouverte est calculé à chaque lecture.

J'ai corrigé deux libellés : « Date et heure » au lieu de « date heure » dans les messages d'erreur, et le statut de la visite en clair dans le dossier du médecin.

- **Modifiés** :
  - `Frontend/src/` : `Pages/Receptionist/addNewPatientModal.jsx`, `Pages/Doctor/DoctorPatientMedicalFolder.jsx`, `Utils/formatApiError.js`
  - `backend/Medical-Monitoring/backend/patient_informations/serializers.py`
  - `backend/fultang-compta-financiere/apps/caisse/` : `models/caisse_journaliere.py`, `serializers/__init__.py` ; `apps/integration/tests_reglages_caisse.py`

## 30. Comptabilité matière, Sprint 1 : sorties, rapports, livraison, inventaire, PDF

J'ai corrigé l'enregistrement d'une sortie de plusieurs articles : l'en-tête, les lignes et la baisse du stock passent maintenant par une seule route, dans une seule transaction ouverte sur la base de l'établissement. Si un article manque en stock, rien n'est enregistré et le message dit lequel. Les articles sont verrouillés pendant l'opération, deux lignes du même article comptent ensemble, et le code, le nom, le type et le prix sont lus dans le catalogue. Le stock ne baisse qu'à un seul endroit (`LigneSortie.save`). L'ancienne route (`POST /sorties/` puis `POST /lignes-sortie/`) est conservée pour les autres appels ; l'écran « Enregistrer une sortie » utilise la nouvelle.

J'ai ajouté les tests des rapports (CM-S1-03) : rapport relu après coup, objet de 100 caractères accepté en entier, envoyés et reçus distincts, rapport reçu et marqué lu par le destinataire.

J'ai corrigé l'objet des rapports : l'écran le coupait à 10 caractères, il en accepte 100 (RAP-1). Les rapports reçus et envoyés sont dans deux onglets distincts.

J'ai ajouté la page « Rapports reçus » du responsable RH : un rapport qui lui était adressé partait sans erreur mais il n'avait aucun écran pour le lire (CM-R9). Il lit le rapport, qui passe à « lu ».

J'ai corrigé le choix « Matériel existant » / « Nouveau matériel » du formulaire de livraison : la case affichait « Matériel existant » décochée et passait en création une fois cochée. Ce sont maintenant deux boutons de choix, « Matériel existant » par défaut (CM-R3).

J'ai retiré les boutons en double de la fenêtre d'un inventaire : il reste « Télécharger PDF » et « Fermer » en bas (CM-R8).

J'ai corrigé les prix du PDF « Liste du matériel » : « 1 500 » s'imprimait « 1 / 5 0 0 », car la police du PDF ne dessine pas l'espace fine du format français (CM-R7).

- **Ajoutés** :
  - `backend/ComptaMatiere/core/tenant_routing/transactions.py`
  - `backend/ComptaMatiere/apps/comptabilite_matiere/serializers/sortie_complete.py`
  - `backend/ComptaMatiere/apps/comptabilite_matiere/tests/` : `test_sortie_complete.py`, `test_rapports_sprint1.py`
  - `Frontend/src/Pages/Infrastructure/RhRapportsPage.jsx`, `Frontend/src/Utils/formatMontantPdf.js`
- **Modifiés** :
  - `backend/ComptaMatiere/apps/comptabilite_matiere/views/livraison_sortie.py` (route `POST /sorties/enregistrer/`)
  - `Frontend/src/Pages/ComptaMatiere/` : `RegisterOutput.jsx`, `AccountantReports.jsx`, `RegisterDelivery.jsx`, `AccountantInventoryArchives.jsx`, `MaterialList.jsx`
  - `Frontend/src/Pages/Infrastructure/infrastructureNavLink.js`, `Frontend/src/Router/` : `AppRouter.jsx`, `appRouterPaths.js`
  - `Frontend/src/constants/apiRoutes.js`, `Frontend/src/services/comptabiliteMatiereApi.js`

## 31. Comptabilité matière, Sprint 2 : circuit des besoins, catalogue, évaluation

J'ai corrigé le changement d'état des besoins : un seul module (`workflow_besoin.py`) décide des passages autorisés (non traité → en cours → approuvé → traité ; rejet possible avant traitement ; traité et rejeté sont définitifs). Avant, chaque écran écrivait librement le statut, et un besoin déjà traité pouvait être rejeté : c'est la cause probable des rejets « aléatoires » vus chez le Directeur. Toutes les routes existantes (PATCH, PUT, `modifier_statut`) passent par ce module ; redemander l'état actuel ne change rien. La ligne du besoin est verrouillée pendant le changement.

J'ai ajouté l'historique des changements d'état (qui, quand, d'où vers où, motif) et la route `POST /besoins/{id}/changer-statut/`, qui exige le motif d'un rejet (BES-3).

J'ai ajouté un code unique à chaque besoin (`BES-<numéro>-<suffixe>`). Avant, l'écran fabriquait « BES-<numéro> » pour relier le besoin à sa demande d'achat : après un nouveau peuplement de la base, le même numéro pouvait désigner un autre besoin. Les besoins existants gardent « BES-<numéro> » pour ne pas casser les demandes d'achat déjà transmises.

J'ai relié les lignes de besoin au catalogue (BES-4, DA-1) : quand une ligne désigne un article, son nom et son prix d'achat viennent du catalogue, et le besoin expose un montant estimé (les lignes hors catalogue ne comptent pas, aucun prix n'est inventé). Les articles d'un besoin ne se modifient plus une fois le besoin examiné.

J'ai ajouté l'évaluation d'un besoin sur le stock réel (EVA-2), `GET /besoins/{id}/evaluation/` : stock, consommation des 90 derniers jours, jours avant rupture, quantité servie depuis le stock, quantité et montant à commander. Un article hors catalogue est signalé « à préciser » au lieu d'être rapproché d'un nom voisin.

J'ai relié le formulaire « Émettre un besoin » au catalogue : choisir un article dans la liste proposée envoie son identifiant ; le formulaire affiche le prix de chaque article et le montant estimé du besoin. Un nom tapé sans choisir dans la liste reste accepté et est signalé « hors catalogue ».

J'ai corrigé l'écran du Directeur : il affiche le nom du demandeur au lieu de « Personnel #<identifiant> » (DIR-1, CM-R2) et le montant estimé du besoin. La demande d'achat transmise à la comptabilité financière porte ce montant au lieu de « quantité × 5 000 FCFA » ou de 50 000 FCFA par défaut, valeurs inventées (DA-1) ; un montant partiel est signalé.

J'ai ajouté la page « Suivi des besoins » du comptable matière : chaque besoin avec son état, ses articles, son historique et le motif d'un rejet (BES-3), et une fenêtre « Évaluer » qui affiche l'évaluation calculée par le serveur (EVA-2).

Deux contrôles arrivent derrière un drapeau, éteints par défaut : `BESOIN_CATALOGUE_OBLIGATOIRE` (une ligne doit désigner un article du catalogue) et `BESOIN_CONTROLE_ROLES` (seul le directeur approuve ou rejette, seul le comptable matière clôture).

- **Ajoutés** :
  - `backend/ComptaMatiere/apps/comptabilite_matiere/` : `workflow_besoin.py`, `evaluation_besoin.py`, `models/historique_besoin.py`, `migrations/0016_besoin_workflow_catalogue.py`, `tests/test_besoins_sprint2.py`
  - `backend/ComptaMatiere/core/tenant_routing/transactions.py`
  - `Frontend/src/Pages/ComptaMatiere/SuiviBesoins.jsx`
- **Modifiés** :
  - `backend/ComptaMatiere/apps/comptabilite_matiere/` : `models/__init__.py`, `models/besoin.py`, `models/ligne_besoin.py`, `serializers/besoin.py`, `serializers/ligne_besoin.py`, `views/besoin.py`
  - `backend/ComptaMatiere/core/settings.py`
  - `Frontend/src/Pages/ComptaMatiere/` : `EmitNeed.jsx`, `AccountantNavLink.js`, `Frontend/src/Pages/Director/DirectorApprovals.jsx`
  - `Frontend/src/Router/` : `AppRouter.jsx`, `appRouterPaths.js`, `Frontend/src/constants/apiRoutes.js`, `Frontend/src/services/comptabiliteMatiereApi.js`

## 32. Socle comptable de la compta financière : moteur d'écritures, numérotation continue, contre-passation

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

## 33. Caisse et règlements de la compta financière : reçus, règlements partiels, avoirs, clôture

Feuille de route « Comptabilité financière et caisse », package 2. Les règles sont dans un seul fichier, `apps/caisse/facturation.py`.

J'ai ajouté la facture patient (`FAC-2026-000001`), qui n'existait pas : la caisse encaissait des actes sans garder ce que le patient devait. Elle passe son écriture au journal des ventes (débit 411, crédit produits) et un acte n'est facturé qu'une fois.

J'ai ajouté le reçu numéroté (`REC-2026-000001`), attribué à la validation, sans trou et jamais réutilisé. L'écriture (débit caisse ou banque, crédit 411) est passée automatiquement. Le reçu imprimé porte le montant en chiffres et en lettres, le payeur, le motif et le reste dû. Le numéro `QT-…` ne sert plus que d'identifiant avant la validation.

J'ai ajouté le règlement des factures : le patient paie tout le reste dû en une fois, sinon l'encaissement est refusé (`PAIEMENT_PARTIEL_REFUSE`), comme un montant supérieur au reste dû. Seule la part d'un assureur se règle à part ; le patient paie alors le reste en une fois. Le solde et le statut de la facture suivent.

J'ai ajouté les avoirs (`AV-2026-000001`), partiels ou totaux, avec motif : écriture inverse au journal des ventes. Un avoir total libère les actes, qui peuvent être facturés à nouveau.

J'ai corrigé les reçus validés, qui pouvaient être modifiés ou supprimés : ils s'annulent maintenant avec un motif. Annulation et avoir sont réservés au comptable financier et à l'administrateur.

J'ai corrigé la clôture de caisse : un écart exige un motif et passe en comptabilité (658 manquant, 758 excédent, comptes paramétrables) ; une caisse clôturée refuse toute opération et ne se rouvre pas. Une nouvelle caisse, standard ou de garde, peut s'ouvrir le même jour : elle reprend l'argent compté à la clôture.

J'ai corrigé le solde théorique : les ordres de paiement en espèces n'en étaient pas retirés, et deux caisses ouvertes le même jour comptaient deux fois les reçus du matin. Une sortie supérieure au contenu de la caisse est refusée.

J'ai corrigé l'exercice retenu en janvier, quand l'ancien et le nouvel exercice sont ouverts ensemble : créer une quittance provoquait une erreur 500.

J'ai corrigé deux écritures simultanées, qui pouvaient recevoir le même identifiant `EC-…`.

À savoir :
- les actes sont annoncés « payés » au suivi médical quand la facture est soldée, pas au premier versement ;
- par assurance, seule la part de l'assureur est réglée : la part du patient reste due sur la facture ;
- annuler un reçu ne retire pas au suivi médical un paiement déjà annoncé ;
- un avoir sur une facture déjà payée crée un trop-perçu, affiché sur la facture ; son remboursement n'est pas encore prévu ;
- le compte de produit vient du catalogue des prestations de l'établissement, ou d'une ligne `ParametreCompte` (`produits_consultation`, `produits_pharmacie`…), sinon du rôle `produits_prestations`.

- **Ajoutés** :
  - `backend/fultang-compta-financiere/apps/caisse/` : `facturation.py`, `montant_en_lettres.py`, `tests_caisse_et_reglements.py`, `models/facture_patient.py`, `serializers/facture_patient.py`, `views/facture_patient_views.py`, `migrations/0007_factures_recus_avoirs.py`
  - `backend/fultang-compta-financiere/apps/comptabilite/migrations/` : `0010_liens_facturation_patient.py`, `0011_comptes_ecart_de_caisse.py`
  - `backend/fultang-compta-financiere/apps/sorties/migrations/0006_ordre_paiement_caisse.py`
  - `Frontend/src/` : `GlobalComponents/FacturesPatients.jsx`, `Pages/Accountant/Quittances/FacturesPatientsPage.jsx`, `Pages/Cashier/FacturesPatientsPage.jsx`, `Utils/imprimerRecu.js`, `services/facturesPatientApi.js`
- **Modifiés** :
  - `backend/fultang-compta-financiere/apps/caisse/` : modèles, serializers, vues, `urls.py`, `tests.py`
  - `backend/fultang-compta-financiere/apps/comptabilite/` : `moteur.py`, `parametrage.py`, `exercice_scope.py`, `flux_operationnels.py`, `views/__init__.py`, `models/audit_log.py`, `models/ecriture_comptable.py`, `tests_socle_ecritures.py`, commandes `seed_*`
  - `backend/fultang-compta-financiere/` : `apps/integration/medical_client.py`, `apps/sorties/models/facture.py`, `apps/sorties/views/__init__.py`, `config/permissions.py`, `README.md`
  - `Frontend/src/` : `Pages/Cashier/` (`PatientInvoiceModal.jsx`, `PatientBillingPanel.jsx`, `CaisseJournaliere.jsx`, `QuittancesValidees.jsx`, `cashierNavLink.js`, `components/cashierPageTitles.js`), `Pages/Receptionist/Encaissement.jsx`, `Pages/Accountant/NavLinks.js`, `Router/`, `constants/apiRoutes.js`

Tests : 37 nouveaux tests, dont un d'opérations simultanées sur PostgreSQL. Aucun nouvel échec : les 47 échecs restants existaient déjà.

## 34. Caisse : liste des patients, création de facture complète, décaissements chez le comptable

J'ai ajouté au caissier la page « Patients » (`/cashier/patients`) : tous les patients, avec recherche par nom, matricule ou téléphone et le reste dû de leurs factures. De là, il enregistre une quittance, crée une facture ou consulte l'historique. Si le suivi médical ne répond pas, la page affiche les patients déjà connus de la caisse et le signale.

J'ai ajouté la création d'une facture par le caissier, depuis « Factures patients » ou « Patients » : échéance, service, prescripteur, actes (quantité et prix unitaire, tarif de l'établissement proposé), payeur et téléphone, assureur et numéro de police, motif, observations. Les actes du suivi médical pas encore facturés sont proposés. Le serveur calcule les montants.

J'ai retiré les décaissements au caissier : la page est passée chez le comptable financier (`/accountant/decaissements`) et le serveur refuse au caissier l'exécution d'un ordre de paiement (403).

J'ai retiré au caissier toutes les sorties d'argent : les dépenses menues se saisissent chez le comptable (« Décaissements », onglet « Dépenses menues »), l'historique et le rapport du caissier ne montrent que les encaissements.

J'ai corrigé la signature des décaissements : la fenêtre acceptait n'importe quel mot de passe. Le serveur le vérifie maintenant auprès du service du personnel (`apps/integration/identite.py`, adresse `SERVICE_PERSONNEL_URL`). Cinq erreurs en 15 minutes bloquent la signature, chaque refus est inscrit à la piste d'audit, et le statut d'un ordre ne se modifie plus directement par l'API.

À savoir :
- la date de facture est celle du jour, non modifiable : la numérotation suit l'ordre des dates ;
- l'argent sorti par le comptable reste déduit du solde théorique de la caisse, sinon la clôture serait fausse.

- **Ajoutés** : `Frontend/src/Pages/Cashier/PatientsPage.jsx`, `Frontend/src/Pages/Cashier/NouvelleFactureModal.jsx`, `Frontend/src/Pages/Accountant/Achats/DepensesMenues.jsx`, `backend/fultang-compta-financiere/apps/integration/identite.py`, migrations caisse `0008_renseignements_facture.py` et comptabilite `0012_audit_refus.py`
- **Déplacé** : `Frontend/src/Pages/Cashier/DecaissementsExécution.jsx` → `Frontend/src/Pages/Accountant/Achats/DecaissementsPage.jsx`
- **API** : `GET /api/caissier/patients/?q=&page=` ; `POST /api/factures-patient/` accepte les renseignements ci-dessus

Tests : 42 tests dans `tests_caisse_et_reglements.py`, tous réussis sur PostgreSQL ; aucun nouvel échec ailleurs.

## 35. Changement d'exercice et clôture de caisse en fin d'année

Le passage d'une année à l'autre ne fonctionnait pas. L'écran refusait d'ouvrir 2027 tant que 2026 était ouvert, et 2026 ne se clôture qu'une fois terminé : le 1er janvier, aucun encaissement n'aurait été possible. L'écran n'envoyait pas non plus l'année, que le serveur exige.

J'ai changé l'ouverture : l'exercice suivant s'ouvre avant la clôture du précédent (deux ouverts au plus, sans année sautée). Les soldes de caisse, banque, créances, dettes et le résultat y sont transférés aussitôt, au journal `JRN`.

J'ai rendu le transfert répétable : tant que l'ancien exercice reste ouvert, « Actualiser le transfert » n'enregistre que ce qui a changé, et la clôture passe le complément définitif. Aucune écriture n'est modifiée ni supprimée. La trésorerie affichée compte déjà l'argent pas encore transféré.

J'ai corrigé la clôture d'exercice :
- elle est tout ou rien : avant, l'exercice pouvait être clôturé sans que les soldes soient transférés ;
- elle est refusée, avec la liste des points à régler, s'il reste une caisse ouverte, un brouillon ou un reçu non comptabilisé. Avant, ils devenaient impossibles à comptabiliser ;
- elle est possible à partir du lendemain du dernier jour, et ouvre l'exercice suivant s'il manque ;
- une écriture en cours pendant la clôture ne peut plus entrer dans l'exercice clôturé.

J'ai corrigé des pertes possibles : le solde d'un compte désactivé était fondu dans le report à nouveau et absent de la balance ; un exercice pouvait être supprimé (avec ses budgets) ou rouvert par l'API, par n'importe quel utilisateur connecté.

J'ai corrigé le mois de janvier : les reçus à comptabiliser, les brouillons et les reçus à annuler de l'ancien exercice disparaissaient des écrans. Une quittance préparée en décembre et validée en janvier compte pour janvier. Les opérations passées entre minuit et 1 h étaient datées de la veille.

J'ai complété la fermeture de caisse : alerte si la caisse d'un jour précédent n'est pas fermée, détail du solde théorique, solde relu avant le comptage. La caisse se ferme même si son exercice a été clôturé entre-temps, et l'argent compté ouvre la caisse suivante, d'une année sur l'autre. Une caisse ne s'ouvre plus sans exercice pour la date du jour.

J'ai corrigé les rapports d'archives (bilan, balance) d'un exercice clôturé, affichés vides, et le nom de la personne qui a clôturé, qui était inventé.

À savoir :
- ouvrir et transférer sont réservés au comptable financier et à l'administrateur ; seul le comptable financier clôture, après l'accord du directeur (section 36) ;
- les budgets ne sont pas reconduits : ils sont définis chaque année ;
- l'ancien script `test_scenarios.sh` rouvrait et supprimait des exercices par l'API (sans connexion) : ce n'est plus possible, les tests automatiques le remplacent ;
- des soldes d'ouverture déjà saisis à la main au journal `JRN` ne sont pas touchés : s'ils diffèrent du calcul, il faut les contre-passer avant la clôture.

- **Ajoutés** : `apps/comptabilite/changement_exercice.py`, `apps/comptabilite/tests_changement_exercice.py`, migration comptabilite `0013_cloture_par_nom.py`, `Frontend/src/Pages/Accountant/Exercices/ChangementExerciceModals.jsx` et `exerciceActif.js`
- **API** : `GET /api/exercices/{id}/controle-cloture/` ; `POST /api/exercices/` accepte un corps vide ; `DELETE` et `PUT` sont retirés

Tests : 19 nouveaux tests ; 100 tests du socle, de la caisse et de l'exercice réussis sur PostgreSQL ; aucun nouvel échec ailleurs.

## 36. Clôture d'exercice : accord du directeur et exactitude du bilan

J'ai ajouté l'accord du directeur : il voit les produits, les charges et le résultat de l'année sur la page « Clôture d'exercice », puis donne son accord. Il ne peut le donner que lorsque le comptable a tout réglé. Si une écriture s'ajoute ensuite, l'accord est à redonner. Seul le comptable financier clôture.

J'ai corrigé le bilan : il ne contenait pas le résultat de l'année, si bien que l'actif et le passif ne s'équilibraient jamais avant la clôture. Une perte reportée s'y lit maintenant en négatif, au lieu d'être additionnée comme un gain.

J'ai corrigé les autres états :
- le tableau des flux comptait les soldes repris de l'année précédente comme de l'argent entré, et la somme de ses trois lignes différait du total ;
- le comparatif des années affichait un résultat calculé sur les seuls paiements, différent de celui de la comptabilité ;
- un ordre de paiement exécuté en décembre et comptabilisé en janvier est une charge de décembre.

J'ai ajouté un contrôle de la caisse avant la clôture : si le compte de caisse diffère de l'argent du tiroir, la clôture est refusée. Le comptable indique d'où vient la différence (banque, fond de départ, écart inexpliqué) avec un motif ; le serveur calcule le montant et passe l'écriture. Un compte de banque négatif et un ordre exécuté sans date sont signalés, un ordre exécuté sans écriture bloque.

J'ai corrigé les dépenses menues : une dépense dont l'écriture échouait était enregistrée quand même. Elle est maintenant refusée.

J'ai corrigé les données de démonstration (`seed_demo`) : les espèces encaissées n'étaient jamais versées à la banque, d'où une caisse trop élevée et une banque négative.

- **Ajoutés** : `Frontend/src/Pages/Director/DirectorClotureExercice.jsx` (avec sa route et son entrée de menu), migration comptabilite `0014_accord_du_directeur.py`
- **API** : `POST /api/exercices/{id}/accord-cloture/`, `POST /api/exercices/{id}/regulariser-caisse/`

Tests : 25 tests dans `tests_changement_exercice.py`, réussis sur PostgreSQL ; aucun nouvel échec ailleurs.

## 37. Budget de l'année défini dans la plateforme

J'ai refait l'onglet « Budgets & Services » de la page des exercices. Le comptable choisit l'année, y compris l'année suivante dès qu'elle est ouverte, puis ajoute, modifie ou supprime les lignes du budget : un service (ou le budget commun à tout l'établissement), une catégorie de dépense et un montant. Un message signale une année dont le budget n'est pas défini.

J'ai ajouté les contrôles côté serveur :
- seuls le comptable financier et l'administrateur définissent le budget ; les autres rôles le consultent ;
- le budget d'un exercice clôturé ne change plus ;
- une seule ligne par service et par catégorie dans l'année ;
- le montant dépensé vient des dépenses réelles et ne se saisit pas ; une ligne entamée ne se supprime pas, ne change pas de catégorie et ne descend pas sous le montant dépensé ;
- chaque création, modification et suppression est inscrite dans la piste d'audit.

J'ai corrigé le calcul du montant dépensé :
- un budget défini en cours d'année compte les dépenses déjà faites dans sa catégorie ;
- `seed_initial` et `seed_demo` créent les mêmes catégories sous deux codes (`CAT-SAL` et `SAL`, par exemple) : le budget défini sur l'un ne voyait pas les paiements de l'autre ;
- la liste s'arrêtait à 20 lignes, ce qui faussait les totaux ;
- le rapport par service affichait le budget de l'année en cours, même pour une autre année.

À savoir : les ordres de paiement et les dépenses menues n'indiquent pas le service. Une dépense est donc imputée au budget commun de sa catégorie, ou à défaut à la première ligne de service de cette catégorie.

- **Ajoutés** : `apps/comptabilite/tests_budget.py`, `Frontend/src/Pages/Accountant/Exercices/BudgetsTab.jsx`

Tests : 9 nouveaux tests, réussis sur PostgreSQL ; aucun nouvel échec ailleurs.

## 38. Une seule page « Encaissements » pour le caissier

J'ai regroupé les pages « Encaissement patients », « Patients » et « Factures patients » du caissier en une seule, « Encaissements », présentée comme l'ancienne liste des patients :
- « À encaisser » : les patients qui ont des actes à payer ou un reste dû, avec le montant ;
- « Tous les patients » : la liste complète avec la recherche ;
- « Encaisser » ouvre le paiement et émet la quittance ; « Historique » montre les reçus du patient ;
- « Nouvel encaissement » permet de détailler les actes (quantités, prix) et les renseignements : service, prescripteur, payeur, assureur, observations.

Le caissier ne crée plus de facture à part : la quittance suffit, y compris pour une hospitalisation. La facture reste créée automatiquement avec la quittance, dans la même opération : si le paiement est refusé, rien n'est enregistré. Le comptable garde sa page « Factures patients ».

Un patient qui devait encore de l'argent sans acte en attente, comme sa part après l'assurance, n'apparaissait pas dans la liste d'attente. Il figure maintenant dans « À encaisser ».

Les anciennes adresses `/cashier/patients` et `/cashier/factures` mènent à la nouvelle page. L'écran de la réception n'a pas changé.

- **Ajoutés** : `Frontend/src/Pages/Cashier/Encaissements.jsx` ; `NouvelleFactureModal.jsx` devient `NouvelEncaissementModal.jsx`
- **Retirés** : `Cashier.jsx`, `PatientsPage.jsx` et `FacturesPatientsPage.jsx` du dossier `Pages/Cashier`
- **API** : `GET /api/caissier/patients-en-attente/?avec_restes_dus=1`

## 39. Quittances comptabilisées visibles, grand livre séparé, nouveaux décaissements

**Quittances.** Une quittance émise par « Encaissements » est comptabilisée automatiquement ; la page « Comptabilisation » ne montrait que celles en attente, elle semblait donc perdue. Un deuxième onglet, « Déjà comptabilisées », les affiche avec le numéro de leur écriture.

**Listes tronquées.** Le serveur envoie ses listes par pages de 20 et l'interface du comptable ne lisait que la première : le journal de 2025 montrait 20 écritures sur 162, et ses totaux étaient faux. Les listes sont maintenant lues en entier.

**Grand livre.** Il a sa propre page et sa propre entrée de menu ; « Journaux comptables » garde le journal et le contrôle de continuité. Le grand livre de tous les comptes additionnait tous les exercices, soldes d'ouverture compris : il porte maintenant sur l'exercice choisi.

**Décaissements.** Le comptable prépare une sortie d'argent sans facture fournisseur (nature, motif, bénéficiaire, montant, numéro de pièce, caisse ou banque) et peut ajouter une nature de dépense. Le directeur approuve ou refuse avec un motif, dans sa nouvelle page « Décaissements ». Le comptable paie ensuite avec son mot de passe : l'écriture et le budget suivent la nature choisie. Un ordre validé ne se modifie plus et ne se supprime plus.

**Factures fournisseurs.** Payer une facture débite toujours le fournisseur. Avant, un paiement classé en « charge » comptait la dépense une deuxième fois et laissait la dette ouverte.

À savoir : les ordres liés à une facture fournisseur gardent l'ancien circuit, où le comptable peut encore cliquer sur « Approuver ». Le fichier de la pièce justificative n'est pas enregistré, seulement son numéro.

- **Ajoutés** : migration sorties `0007_decaissements_sans_facture.py`, `apps/sorties/tests_decaissements.py`, `config/pagination.py`, `Ecritures/GrandLivre.jsx`, `Achats/NouveauDecaissementModal.jsx`, `Director/DirectorDecaissements.jsx`
- **API** : `GET /api/quittances/comptabilisees/`, `PATCH /api/ordres-paiement/{id}/refuser/`, `POST /api/ordres-paiement/` sans facture, `?page_size=` (500 au plus) sur les listes

Tests : 8 nouveaux tests, réussis sur PostgreSQL ; aucun nouvel échec ailleurs.

## 40. Parcours patient : contrôles faits par le serveur (délivrance, allergies, lits)

Constats PHA-4, PHA-6, PHA-7, CON-3, HOS-3 et HOS-A1 : les écrans étaient corrigés, mais le serveur laissait encore passer les cas interdits.

J'ai corrigé la délivrance : la seconde adresse (`pharmacie/delivrances/`) délivrait un médicament sans paiement ni sortie de stock ; elle suit maintenant les mêmes contrôles que l'écran du pharmacien. Seul le pharmacien délivre (la réception le pouvait). Le stock baisse de la quantité remise, et non de la quantité prescrite ; une quantité nulle ou illisible est refusée. L'état « délivrée » ne peut plus être écrit par une simple modification de la prescription, et une délivrance enregistrée ne se modifie ni ne se supprime.

J'ai ajouté le contrôle des allergies côté serveur : une prescription qui correspond à une allergie connue du patient est refusée (409 `ALLERGIE_CONNUE`) tant que le médecin ne confirme pas. Les écrans du médecin et du spécialiste affichent la fenêtre « Prescrire quand même » à partir de cette réponse.

J'ai corrigé l'attribution des lits : la salle et le lit doivent exister dans le module Infrastructures, et la salle ne doit être ni en maintenance ni hors service. Un patient en cours de sortie garde son lit jusqu'à la validation médicale de sa sortie. Une hospitalisation ne se confirme plus sans lit : le bouton « Hospitalisé » ouvre directement le choix de la salle et du lit. La fenêtre propose tous les lits de la salle, et non le nombre de places libres.

- **Ajoutés** :
  - `backend/Medical-Monitoring/backend/medical_workflow/allergies.py`
- **Modifiés** :
  - `backend/Medical-Monitoring/backend/medical_workflow/` : `views.py`, `serializers.py`, `scope.py`, `tests/test_lits.py`, `tests/test_paiement_par_acte.py`
  - `backend/Medical-Monitoring/backend/core/interne/routes.py`
  - `backend/tests/isolation/test_functional_service_isolation.py`
  - `Frontend/src/services/doctorApi.js`
  - `Frontend/src/Pages/Doctor/ConsultationPage.jsx`, `Frontend/src/Pages/Specialist/SpecialistConsultationPage.jsx`
  - `Frontend/src/Pages/Nurse/` : `NurseHospitalizations.jsx`, `NurseAssignRoomModal.jsx`

Tests : 10 nouveaux tests. Aucun nouvel échec : les 14 échecs restants du suivi médical existaient déjà. Le test d'isolation modifié demande la plateforme complète et n'a pas été relancé.

## 41. Parcours patient : dossier complet, reste dû, paiement expiré, doublons

J'ai corrigé le dossier du patient (DOS-A1) : le médecin et l'infirmier qui suivent un patient dans leur service voient toutes ses visites et consultations, dans tous les services (RG-PP-10). Le dossier reste fermé aux soignants qui ne suivent pas ce patient, une visite non payée n'y figure pas, et agir sur une visite demande toujours d'en avoir la charge. Le médecin et le spécialiste voient aussi les soins infirmiers. Chez le spécialiste, un résultat validé s'affichait « En attente », sans son contenu : il est maintenant montré.

J'ai corrigé la sortie (CLO-2) : l'accueil voit ce qui reste à payer avant d'enregistrer la sortie, et non après. Si l'établissement exige le solde, la sortie est refusée dès cette étape.

J'ai corrigé le paiement expiré (TRI-1) : le patient quitte la salle d'attente de l'infirmier si son paiement expire avant le triage. La caisse lui représente alors la consultation « paiement expiré, à renouveler » et une nouvelle quittance fait repartir le délai ; avant, la visite restait « déjà payée » et ne pouvait plus être débloquée. Une consultation déjà commencée par le médecin n'est jamais facturée deux fois.

J'ai corrigé les doublons (ACC-3) : quand la date de naissance manque, le serveur signale les dossiers du même nom (409 `DOSSIER_PROBABLE`) et l'accueil confirme qu'il s'agit d'une autre personne. Même nom, même prénom et même date de naissance : toujours refusé.

- **Ajoutés** :
  - `backend/Medical-Monitoring/backend/medical_workflow/tests/test_dossier_sortie_doublon.py`
  - `Frontend/src/GlobalComponents/SoinsVisite.jsx`
- **Modifiés** :
  - `backend/Medical-Monitoring/backend/medical_workflow/` : `scope.py`, `views.py`, `views_interne.py`, `models/visit.py`
  - `backend/Medical-Monitoring/backend/patient/serializers.py`
  - `backend/fultang-compta-financiere/apps/integration/` : `medical_client.py`, `tests_reglages_caisse.py`
  - `Frontend/src/Pages/Receptionist/` : `VisitesEnCours.jsx`, `addNewPatientModal.jsx`
  - `Frontend/src/Pages/Doctor/DoctorPatientMedicalFolder.jsx`, `Frontend/src/Pages/Specialist/SpecialistPatientDossier.jsx`
  - `Frontend/src/services/` : `doctorApi.js`, `nurseApi.js`, `patientRegistrationApi.js`
  - `Frontend/src/constants/apiRoutes.js`

Tests : 7 nouveaux tests. Aucun nouvel échec : les 14 échecs du suivi médical et les 45 de la compta financière existaient déjà.

## 42. Parcours patient : clôture par l'accueil, produit de la famille, visite sans médecin

Tâches T9 et T12 de la feuille de route ; constats CLO-2 et DOS-A1.

J'ai corrigé la clôture : seul l'accueil (ou l'administrateur) enregistre la sortie ou l'annulation d'une visite ; le médecin pouvait encore le faire par le serveur. Annuler une visite suit la même règle de solde que la terminer. Une visite close ne se rouvre pas.

J'ai corrigé deux façons de contourner le paiement : une simple modification de la visite pouvait lever le passage à la caisse ou la déclarer en urgence, et une visite pouvait être supprimée avec ce que le patient devait. Ces informations ne changent plus que par leur propre action (caisse, urgence, triage), et une visite ne se supprime plus.

J'ai corrigé la fausse dette en urgence : un médicament apporté par la famille, remis sans sortir du stock, était compté dans le reste dû et à la caisse. Il est maintenant marqué « apporté par la famille » et n'est plus réclamé. Les médicaments remis avant cette correction gardent leur état.

J'ai corrigé la visite sans service ni médecin orienté : elle n'apparaissait chez aucun médecin. Elle est visible de tous les médecins une fois l'accès aux soins ouvert, puis revient à celui qui ouvre la consultation. Une visite ouverte à l'accueil prend le service du médecin orienté, et non plus celui de l'accueil, où aucun soignant ne la voyait.

- **Ajoutés** :
  - `backend/Medical-Monitoring/backend/medical_workflow/migrations/0030_medicament_fourni_par_famille.py`
- **Modifiés** :
  - `backend/Medical-Monitoring/backend/medical_workflow/` : `views.py`, `scope.py`, `serializers.py`, `models/consultation.py`, `tests/test_dossier_sortie_doublon.py`
  - `backend/fultang-compta-financiere/apps/integration/` : `medical_client.py`, `tests_reglages_caisse.py`
  - `Frontend/src/services/doctorApi.js` (fonction de clôture par le médecin retirée, aucun écran ne l'appelait)

## 43. Parcours patient : messages dans l'application

Tâche T18 de la feuille de route ; constat ALR-1.

J'ai corrigé les messages du médecin, du spécialiste, de l'infirmier, du laboratoire et du pharmacien : une quarantaine de fenêtres du navigateur sont remplacées par des messages et des questions de l'application. En cas d'erreur, l'écran montre la raison donnée par le serveur (paiement manquant, stock insuffisant…) au lieu d'un texte général. Chez le spécialiste, l'échec de l'enregistrement des champs de la spécialité est maintenant signalé.

J'ai corrigé la fin de session : la page de connexion explique que la session a expiré, au lieu d'une fenêtre du navigateur. Un rôle sans page prévue y est aussi signalé.

Reste ouvert : le choix de langue (I18N-1), qui touche l'en-tête commun à tous les sous-groupes.

- **Ajoutés** :
  - `Frontend/src/Utils/notifier.js`
- **Modifiés** :
  - `Frontend/src/Pages/Doctor/` : `ConsultationPage.jsx`, `DoctorExamsList.jsx`, `DoctorPatientMedicalFolder.jsx`
  - `Frontend/src/Pages/Specialist/` : `SpecialistConsultationPage.jsx`, `SpecialistExamsList.jsx`, `SpecialistAppointments.jsx`
  - `Frontend/src/Pages/Nurse/` : `NurseHospitalizations.jsx`, `NurseExams.jsx`
  - `Frontend/src/Pages/Pharmacist/` : `PharmacistDailySales.jsx`, `PharmacistDelivery.jsx`, `PharmacistEmitNeed.jsx`, `PharmacistInventory.jsx`, `PharmacistPrescriptions.jsx`, `PharmacistReports.jsx`
  - `Frontend/src/Pages/Authentication/Login.jsx`, `Frontend/src/Utils/setupAuthRefresh.js`, `Frontend/src/hooks/useLaboratoryData.js`

## 44. Parcours patient : tests remis en état, chaîne complète, lancement à chaque livraison

Tâche T19 de la feuille de route.

J'ai corrigé la modification d'un patient : changer un seul champ était toujours refusé par le serveur. L'adresse saisie à l'accueil n'était donc jamais rattachée au dossier, sans message. Modifier un dossier remplaçait aussi le code du patient et son numéro de sécurité sociale par de nouveaux, quand l'écran ne les renvoyait pas : ils sont maintenant gardés. Les adresses et les numéros perdus avant cette correction ne sont pas récupérés.

J'ai corrigé la création directe d'un examen, d'une prescription ou d'une hospitalisation : elle évitait les contrôles faits depuis la consultation ou la visite (service activé, séjour déjà demandé). Le serveur la refuse (405) ; aucun écran ne l'utilisait. La lecture et le suivi ne changent pas.

J'ai corrigé les 14 tests du suivi médical en échec. Neuf étaient périmés ou mal écrits ; les cinq autres signalaient les deux défauts ci-dessus. 18 tests n'étaient jamais lancés (fichiers `__init__.py` manquants) : ils le sont, et deux d'entre eux étaient aussi périmés. Chaque test tourne dans un établissement de test, réussit dans n'importe quel ordre et n'appelle plus de vrai service.

J'ai ajouté le test de la chaîne patient, caisse, pharmacie, stock, comptabilité : la passerelle et les trois services tournent pour de vrai, chaque étape est faite avec le rôle de son acteur. La connexion et les écrans n'y sont pas couverts.

Avant de livrer : `Fultang-Core/backend/tests/lancer_tests.sh` (environ une minute, Docker suffit). GitHub lance la même commande à chaque demande de fusion et à chaque envoi sur `main`.

Reste ouvert : quand l'établissement laisse la famille fournir les médicaments (réglage par défaut), la caisse les réclame quand même et la pharmacie attend ce paiement. À trancher avec la pharmacie facultative. Les tests de la compta financière (45 échecs déjà connus) ne sont pas dans cette commande.

- **Ajoutés** :
  - `backend/tests/lancer_tests.sh`, `backend/tests/parcours/test_chaine_paiement.py`
  - `.github/workflows/tests-parcours-patient.yml` (à la racine du dépôt)
  - `__init__.py` dans `backend/Medical-Monitoring/backend/` : `patient_informations/tests/`, `patient_informations/tests/endpoint_appointments/`, `patient/tests/endpoint_export/`
- **Modifiés** :
  - `backend/Medical-Monitoring/backend/patient/` : `views.py`, `serializers.py`
  - `backend/Medical-Monitoring/backend/medical_workflow/views.py`
  - `backend/Medical-Monitoring/backend/test_django_search.py` (script devenu un vrai test)
  - les tests de `patient/`, `patient_informations/` et `medical_workflow/`, dont `medical_workflow/tests/contexte.py`

## 45. Parcours patient et compta financière : paiement expiré et factures patient réunis

Les sections 33 et 38 (factures, reçus annulables) et les sections 41 et 42 (paiement expiré, médicament de la famille) modifiaient le même calcul de la caisse. J'ai réuni les deux ; les règles de la compta financière ne changent pas.

J'ai corrigé le renouvellement d'une consultation expirée : elle a déjà une facture soldée, donc la caisse aurait refusé de la facturer une seconde fois (`ACTE_DEJA_FACTURE`) et le patient serait resté bloqué. Une nouvelle facture est maintenant acceptée, dans ce seul cas : le suivi médical confirme que le paiement a expiré, la facture précédente est soldée et rien n'a été encaissé depuis. La vérification est refaite au moment d'enregistrer : deux caissiers ne peuvent pas facturer deux fois. Si le suivi médical ne répond pas, la règle habituelle s'applique.

Le renouvellement suit les corrections du comptable : un reçu annulé ou une facture annulée par avoir ne renouvelle rien, et la consultation redevient due. Une facture de renouvellement pas encore payée n'est comptée qu'une fois dans le reste dû. Un médicament apporté par la famille n'entre toujours dans aucune facture.

À savoir : si un médicament est déjà sur une facture non payée quand la famille l'apporte, la facture reste due ; le comptable la corrige par un avoir.

- **Modifiés** :
  - `backend/fultang-compta-financiere/apps/integration/` : `medical_client.py`, `tests_reglages_caisse.py`
  - `backend/fultang-compta-financiere/apps/caisse/` : `facturation.py`, `views/facture_patient_views.py`, `tests_caisse_et_reglements.py`
  - `backend/tests/parcours/test_chaine_paiement.py` : la caisse encaisse par la facture, comme la page « Encaissements », et l'écriture automatique est vérifiée

Tests : 1 nouveau test et 2 complétés, réussis. Compta financière : 266 tests, les 45 échecs sont exactement ceux d'avant la réunion. Suivi médical (261 tests) et chaîne complète réussis ; l'interface se construit. Le renouvellement n'a pas été rejoué à l'écran.

## 46. Lancement : modèle `.env.email.example` remis pour le service des établissements

Anomalie AH-12.

J'ai corrigé le premier lancement sur une copie neuve du dépôt : `demarrer.sh` copie le modèle `.env.email.example`, cité à la section 26 mais absent de la branche (Git ignore les fichiers `.env.*`). Sans lui, le service des établissements ne démarrait pas et toute connexion répondait « Tenant Service injoignable ».

Le modèle ne contient aucun secret et ne remplace pas un `.env.email` déjà présent. À savoir pour l'Axe 1 : avec des valeurs vides, un établissement se crée mais le lien d'activation de son administrateur ne part pas ; il faut une vraie adresse d'envoi dans `.env.email`.

- **Ajoutés** :
  - `backend/tenant-service/.env.email.example`
