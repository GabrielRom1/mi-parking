from datetime import datetime
from zoneinfo import ZoneInfo

from sqlalchemy.orm import joinedload

from app.database import db

STATUSES = ('Open', 'In Progress', 'Resolved')
INCIDENT_TYPES = ('Spot Occupied by Unauthorized Vehicle', 'Spot Blocked/Inaccessible', 'Other')


def _puerto_rico_now():
	"""Saved without a time zone in Puerto Rico time, like reservation times."""
	return datetime.now(ZoneInfo('America/Puerto_Rico')).replace(tzinfo=None, microsecond=0)


class IncidentReport(db.Model):
	__tablename__ = 'incident_reports'

	# id int AUTO_INCREMENT PRIMARY KEY,
	id = db.Column(db.Integer, primary_key=True)

	# user_id int NOT NULL,
	# FOREIGN KEY (user_id) REFERENCES users(id),
	user_id = db.Column(db.Integer, db.ForeignKey('users.id'))
	user = db.relationship('User', backref=db.backref('incident_reports', lazy=True))

	# reservation_id int NOT NULL,
	# FOREIGN KEY (reservation_id) REFERENCES reservations(id) unique,
	reservation_id = db.Column(db.Integer, db.ForeignKey('reservations.id'), nullable=False, unique=True)
	reservation = db.relationship('Reservation', back_populates='incident_report', uselist=False, foreign_keys=[reservation_id])

	# description varchar(500) NULL,
	description = db.Column(db.String(500), nullable=True)

	# photo_path varchar(255) NULL,
	photo_path = db.Column(db.String(255), nullable=True)

	# incident_type ENUM('Spot Occupied by Unauthorized Vehicle', 'Spot Blocked/Inaccessible', 'Other') NOT NULL,
	incident_type = db.Column(db.Enum(*INCIDENT_TYPES), nullable=False)

	# status ENUM('Open', 'In Progress', 'Resolved') NOT NULL DEFAULT 'Open',
	status = db.Column(db.Enum(*STATUSES), nullable=False, default='Open')

	# admin_notes varchar(500) NULL,
	admin_notes = db.Column(db.String(500), nullable=True)

	# replacement_reservation_id int NULL,
	# FOREIGN KEY (replacement_reservation_id) REFERENCES reservations(id),
	replacement_reservation_id = db.Column(db.Integer, db.ForeignKey('reservations.id'), nullable=True)
	replacement_reservation = db.relationship('Reservation', foreign_keys=[replacement_reservation_id])

	# created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
	created_at = db.Column(db.DateTime, nullable=False, default=_puerto_rico_now)

	@classmethod
	def count_by_status(cls, reservation_ids):
		"""Number of incident reports per status for the given reservations."""
		if not reservation_ids:
			return {}
		rows = (
			db.session.query(cls.status, db.func.count(cls.id))
			.filter(cls.reservation_id.in_(reservation_ids))
			.group_by(cls.status)
			.all()
		)
		return dict(rows)

	@classmethod
	def count_all_by_status(cls):
		"""Number of incident reports per status, across all reports."""
		rows = (
			db.session.query(cls.status, db.func.count(cls.id))
			.group_by(cls.status)
			.all()
		)
		return dict(rows)

	@classmethod
	def get_for_admin(cls, status=None):
		"""All reports for the admin list (REQ.4.2), newest first, optionally only one status."""
		from app.models.Reservations import Reservation
		from app.models.Spots import Spots

		query = cls.query.options(
			joinedload(cls.user),
			joinedload(cls.reservation).joinedload(Reservation.spot).joinedload(Spots.lot),
		)
		if status is not None:
			query = query.filter(cls.status == status)
		return query.order_by(cls.created_at.desc(), cls.id.desc()).all()

	@classmethod
	def get_for_user(cls, user_id):
		from app.models.Reservations import Reservation
		from app.models.Spots import Spots

		return (
			cls.query.options(
				joinedload(cls.reservation).joinedload(Reservation.spot).joinedload(Spots.lot),
				joinedload(cls.replacement_reservation).joinedload(Reservation.spot).joinedload(Spots.lot),
			)
			.filter(cls.user_id == user_id)
			.order_by(cls.created_at.desc(), cls.id.desc())
			.all()
		)

	@classmethod
	def get_report_by_id(cls, report_id):
		return cls.query.filter_by(id=report_id).first()

	def update_review(self, status, admin_notes):
		"""Save an admin's review. Empty notes are stored as NULL."""
		self.status = status
		self.admin_notes = admin_notes or None
		db.session.commit()
