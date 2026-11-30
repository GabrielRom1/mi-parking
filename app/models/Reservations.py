# CREATE TABLE reservations(
from app.database import db
from app.models.Roles import Role
from app.models.User import User

from .Spots import Spots

class Reservation(db.Model):
	__tablename__ = 'reservations'

	# 	id int AUTO_INCREMENT PRIMARY KEY,
	id = db.Column(db.Integer, primary_key=True)

	# 	user_id int NOT NULL,
	# 	FOREIGN KEY (user_id) REFERENCES users(id),
	user_id = db.Column(db.Integer, db.ForeignKey('users.id'))
	user = db.relationship('User', backref=db.backref('reservations', lazy=True))

	# 	spot_id int NOT NULL,
	# 	FOREIGN KEY (spot_id) REFERENCES spots(id)
	spot_id = db.Column(db.Integer, db.ForeignKey('spots.id'))
	spot = db.relationship('Spots', backref=db.backref('reservations', lazy=True))

	# 	start_time DATETIME NOT NULL,
	start_time = db.Column(db.DateTime, nullable=False)

	# 	end_time DATETIME NOT NULL,
	end_time = db.Column(db.DateTime, nullable=False)

	# 	status ENUM('Active', 'Completed', 'Cancelled') NOT NULL DEFAULT 'Active',
	status = db.Column(db.Enum('Active', 'Completed', 'Cancelled', name='reservation_status'), nullable=False, default='Active')

	# 	check_in_time DATETIME NULL,
	check_in_time = db.Column(db.DateTime, nullable=True)

	# 	check_out_time DATETIME NULL,
	check_out_time = db.Column(db.DateTime, nullable=True)

	# 	checkout_reminder_sent_at DATETIME NULL,
	checkout_reminder_sent_at = db.Column(db.DateTime, nullable=True)

	# 	cancelation_reason varchar(500) NULL,
	cancelation_reason = db.Column(db.String(500), nullable=True)

	# Two columns in incident_reports point here, so say which one this uses.
	incident_report = db.relationship('IncidentReport', back_populates='reservation', uselist=False, foreign_keys='IncidentReport.reservation_id')

	@classmethod
	def active_overlapping(cls, start, end):
		"""Active reservations that share any time with [start, end)."""
		return cls.query.filter(
			cls.status == 'Active',
			cls.start_time < end,
			cls.end_time > start,
		)

	@classmethod
	def for_usage_report(cls, spot_ids, start, end, role_name=None):
		"""Reservations on the given spots that share time with [start, end) and weren't cancelled.
		With `role_name`, only those made by users with that role."""
		if not spot_ids:
			return []
		query = cls.query.filter(
			cls.spot_id.in_(spot_ids),
			cls.status != 'Cancelled',
			cls.start_time < end,
			cls.end_time > start,
		)
		if role_name:
			query = query.join(cls.user).join(User.role).filter(Role.name == role_name)
		return query.all()

	@classmethod
	def create(cls, user, spot, start, end):
		"""The caller adds and commits."""
		return cls(user=user, spot=spot, start_time=start, end_time=end, status='Active')

	@classmethod
	def get_reserved_spot_ids(cls, floor_ids):
		"""Return spot IDs with reservations on any of the supplied floors."""
		if not floor_ids:
			return set()
		return {
			spot_id
			for (spot_id,) in cls.query.join(Spots)
			.filter(Spots.lot_id.in_(floor_ids))
			.with_entities(cls.spot_id)
			.all()
		}
	@classmethod
	def active_overlapping(cls, start, end):
		"""Active reservations that share any time with [start, end)."""
		return cls.query.filter(
			cls.status == 'Active',
			cls.start_time < end,
			cls.end_time > start,
		)

	@classmethod
	def active_without_check_in_before(cls, deadline):
		"""Active reservations without check-in that started by the deadline."""
		return cls.query.filter(
			cls.status == 'Active',
			cls.check_in_time.is_(None),
			cls.start_time <= deadline,
			db.or_(~cls.incident_report.has(), cls.end_time <= deadline),
		)

	@classmethod
	def checked_in_without_checkout_reminder_before(cls, deadline):
		"""Reservations due for a checkout reminder by deadline."""
		return cls.query.filter(
			cls.status == 'Active',
			cls.check_in_time.isnot(None),
			cls.check_out_time.is_(None),
			cls.checkout_reminder_sent_at.is_(None),
			cls.end_time <= deadline,
		)

	@classmethod
	def checked_in_without_checkout_before(cls, deadline):
		"""Reservations past their checkout grace period without checking out."""
		return cls.query.filter(
			cls.status == 'Active',
			cls.check_in_time.isnot(None),
			cls.check_out_time.is_(None),
			cls.end_time <= deadline,
		)

	@classmethod
	def create(cls, user, spot, start, end):
		"""The caller adds and commits."""
		return cls(user=user, spot=spot, start_time=start, end_time=end, status='Active')
